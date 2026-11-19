"""
Idea 163 (measurement only, owner 2026-11-18): how the gain of idea 149's cached variants (V2 onion cache, V3 cell table)
against the plain whole-mesh draw shrinks as the camera moves faster and jumps. Measurement only: no pass or fail for
the methods. The verdict is the timing's usability (A/A control), as idea 156 does it.

Stages (the pipeline engine of playground/_shared):

    source     the pins, then idea 101's recorded meshes and held-out far cap views, read, never re-run
    tool       this idea's tool at its pin, its self-check, and the same-as-149 count check (scripts/same_as_149_check.py)
    paths      per mesh, setting and path seed: the camera path of every held-out view (path files for the tool)
    estimate   full run: the time estimate scaled from the quick run; seeds 1337 + 2 more if 3 hours or less, else 1337
    timing     per mesh, setting and seed: the tool with whole, live, live again (A/A), V2 and V3 on the path files
    score      per setting, tier and mesh: gains with 95 % bootstrap ranges, A/A control, hit rates, network runs,
               break-even points, p50 / p95 / p99 of the host decision time; the precheck's numbers beside
    summary    gate_summary.md; the timing-usability decision by GateSpec (per tier); quick never decides

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

Network: every network runs on the GPU in the tool's compute shader (weights of idea 149, read only). No CPU network work.
Plan: .ignore/implementation/plan_gpu_visibility_jumpy_camera.md. Ideas 149 and 160 are frozen: read and copied from only.
"""
from __future__ import annotations

import functools
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import jumpy_core as J  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from cpu_network_rule import refuse_cpu_training_env  # noqa: E402

CONFIG_NAME = "gpu_visibility_jumpy_camera.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
FROZEN = fc.REPO / CFG["frozen_tool"]
SRC = CFG["source"]
SETTINGS = J.setting_list(CFG)
SETTING_NAMES = [s["name"] for s in SETTINGS]
FRAMES = int(CFG["frames"])
FRAMES_PER_SAMPLE = {"fast": 64, "middle": 256, "careful": 512}  # idea 149's timing settings
if CFG["frames_per_sample"] not in FRAMES_PER_SAMPLE or FRAMES_PER_SAMPLE[CFG["frames_per_sample"]] % FRAMES:
    raise SystemExit("frames_per_sample must be a setting whose frame count is a whole number of path cycles")
WARM_CYCLES = FRAMES_PER_SAMPLE[CFG["frames_per_sample"]] // FRAMES  # path cycles per warm timer query
TIERS: Dict[str, List[str]] = CFG["tiers"]
ARM_ORDER = J.ARMS
GIB = 1024.0 ** 3
GATE = CFG["gate"]
DECLARED = ("MEASUREMENT ONLY, no pass or fail (owner, multiple choice, 2026-11-18, owner_decisions items 138 and 139). "
            "The decision below is the usability of the timing (A/A control, every row present), never a verdict on a cache.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="size tier",
    criteria=(Criterion("aa_abs_error", "<=", float(CFG["aa_ratio_max"])),
              Criterion("aa_halfwidth", "<=", float(CFG["aa_half_width_max"])),
              Criterion("rows_missing", "==", 0)),
    quantifier_phrase="for every size tier",
    min_units=len(TIERS),
    model_scored=False,
    baseline="none: a measurement. The A/A control (the live baseline timed twice, in shuffled rounds of the same run) "
             "is the noise control; the cache gains are reported, never gated",
    min_views_full=108, min_seeds_full=1,
    notes="a FAIL here means a tier's timing is not trustworthy (its A/A control is outside the limits, or a row is missing); "
          "it never says that a cache is slower or faster. Holes are reported only.")


def guarded(fn):
    """A ValueError from a pure rule ends the stage as StepFailed, so the run writes a verdict, not a traceback."""
    @functools.wraps(fn)
    def run(ctx: Context):
        try:
            return fn(ctx)
        except ValueError as exc:
            raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
    return run


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _pin_check(pins: Dict[str, str]) -> None:
    problems = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            problems.append(f"{rel} is not pinned")
        elif not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} changed")
    if problems:
        raise fc.StepFailed("pinned inputs changed or are missing: " + "; ".join(problems[:8]))


def renderer_problem(header: Dict[str, str], required: str) -> Optional[str]:
    """None when the renderer named in the header contains `required` (the RTX 3080), else what it says."""
    renderer = header.get("renderer", "")
    if required not in renderer:
        return f"renderer {renderer!r} does not contain {required!r}"
    return None


def _poses(mesh: str) -> np.ndarray:
    """(poses, 14) of idea 95's poses.csv: index, eye, target, up, fovy, azimuth, elevation, radius. Row = the tool's row."""
    return np.loadtxt(fc.REPO / SRC["idea95_root"] / "05_costs" / mesh / "poses.csv", delimiter=",", skiprows=2, ndmin=2)


def _seeds_for(setting: Dict[str, Any], seeds: List[int]) -> List[int]:
    return J.seeds_of(setting, seeds, int(CFG["base_seed"]))


def _tool_common(info: Dict[str, Any]) -> List[str]:
    return [*info["mesh_args"], "--max-group", str(int(CFG["max_group"])),
            "--rig", ",".join(f"{v:.9g}" for v in info["rig_centre"]), "--unit", f"{info['unit_radius']:.9g}",
            "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
            "--hiz-base", str(int(CFG["hiz_base"])), "--hiz-levels", str(int(CFG["hiz_levels"]))]


def _full_view_counts() -> Dict[str, int]:
    """Held-out views per mesh of the full run (idea 101's recorded cap rows), for the full-run projection."""
    state = json.loads((fc.REPO / SRC["idea101_root"] / "state.json").read_text(encoding="utf-8"))
    src = state["stages"]["source"]["outputs"]["meshes"]
    return {m: len(src[m]["cap_far_rows"]) for m in CFG["meshes"]}


def _projection(rates: Dict[str, Any], views_by_mesh: Dict[str, int], seeds: List[int]) -> Dict[str, Any]:
    """Full-run minutes from a completed quick run's measured per-frame time and tool start-up. Three seeds when that is
    within the limit, else seed 1337 alone. ValueError on a rate that is not positive."""
    per_frame, start = float(rates["timing_s_per_frame"]), float(rates["tool_start_s"])
    if not per_frame > 0.0:
        raise ValueError("the quick run's per-frame time is not positive")
    rounds_total = int(CFG["warmup"]) + int(CFG["repeats"])

    def minutes(seed_list: List[int]) -> float:
        total = 0.0
        for setting in SETTINGS:
            for seed in _seeds_for(setting, seed_list):
                for m in CFG["meshes"]:
                    frames = views_by_mesh[m] * len(ARM_ORDER) * rounds_total * FRAMES * (1 + WARM_CYCLES)
                    total += frames * per_frame + start
        return total / 60.0

    m3, m1 = minutes(seeds), minutes([int(CFG["base_seed"])])
    used = seeds if m3 <= float(CFG["estimate_limit_minutes"]) else [int(CFG["base_seed"])]
    return {"timing_s_per_frame": per_frame, "tool_start_s": start, "full_minutes_three_seeds": round(m3, 1),
            "full_minutes_one_seed": round(m1, 1), "seeds_used": used,
            "limit_minutes": float(CFG["estimate_limit_minutes"])}


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check(CFG["pins"])
        state = json.loads((fc.REPO / SRC["idea101_root"] / "state.json").read_text(encoding="utf-8"))
        src = state["stages"]["source"]["outputs"]["meshes"]
        meshes: Dict[str, Any] = {}
        for m in ctx.p["mesh_names"]:
            e = src[m]
            cap = [int(v) for v in e["cap_far_rows"]]
            n = int(ctx.p["views"]) or len(cap)  # 0 = every held-out view (full run)
            pick = np.linspace(0, len(cap) - 1, n).round().astype(int).tolist()
            meshes[m] = {"tier": e["tier"], "triangles": int(e["triangles"]), "fovy": float(e["fovy"]),
                         "mesh_args": [str(a) for a in e["mesh_args"]], "rig_centre": [float(v) for v in e["rig_centre"]],
                         "unit_radius": float(e["unit_radius"]), "views": [cap[i] for i in pick], "cap_rows": cap}
        print(f"  idea 101 read: {len(meshes)} mesh(es), {ctx.p['views'] or 'all'} held-out views each")
        weights_ok = [m for m in ctx.p["mesh_names"] if fc.sha256_file(fc.REPO / CFG["weights_149"][m]["path"]) != CFG["weights_149"][m]["sha256"]]
        if weights_ok:
            raise fc.StepFailed(f"149's weights changed or are missing: {weights_ok}")
        return {"meshes": meshes, "order": list(ctx.p["mesh_names"])}
    return Stage("source", guarded(fn), "the pins, then idea 101's recorded meshes and held-out far cap views, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if not FROZEN.is_file():
            raise Incomplete(f"{CFG['frozen_tool']} (idea 149's pinned tool) is missing")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        if fc.sha256_file(FROZEN) != CFG["frozen_tool_sha256"]:
            raise fc.StepFailed(f"{CFG['frozen_tool']} is {fc.sha256_file(FROZEN)}, pinned {CFG['frozen_tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--mode", "selfcheck"], log=log)
        check_dir = ctx.stage_dir / "same_as_149"
        mesh = CFG["quick"]["mesh"]
        fc.run([sys.executable, str(_scripts / "same_as_149_check.py"), "--out", str(check_dir), "--mesh", mesh, "--views", "2"],
               log=ctx.stage_dir / "same_as_149.log")
        check = json.loads((check_dir / "same_as_149.json").read_text(encoding="utf-8"))
        if not check["same_as_149"]:
            raise fc.StepFailed(f"this idea's tool does not reproduce idea 149's counts: {check['mismatches']}")
        return {"tool": CFG["tool"], "tool_sha256": CFG["tool_sha256"], "frozen_tool": CFG["frozen_tool"],
                "self_check_log": _rel(ctx, log), "same_as_149": _rel(ctx, check_dir / "same_as_149.json"),
                "startup_seconds": check["startup_seconds"]}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, its self-check, and the same-as-149 count check")


def paths_stage() -> Stage:
    def fn(ctx: Context):
        frames = FRAMES
        out: Dict[str, Any] = {}
        seeds = [int(s) for s in ctx.p["seeds"]]
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            poses = _poses(m)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            out[m] = {}
            for si, setting in enumerate(SETTINGS):
                if setting["name"] not in ctx.p["settings"]:
                    continue
                out[m][setting["name"]] = {}
                for seed in _seeds_for(setting, seeds):
                    paths: Dict[int, np.ndarray] = {}
                    for row in info["views"]:
                        eye0, target, up = poses[row, 1:4], poses[row, 4:7], poses[row, 7:10]
                        axis = J.camera_axis(eye0, target, up)
                        paths[row] = J.sweep_path(eye0, info["rig_centre"], axis, setting["speed_deg"], frames,
                                                  setting["teleport_every"], (seed, row, si))
                    path = folder / f"{setting['name']}_seed{seed}.csv"
                    J.write_path_file(path, paths, frames,
                                      f"idea 163 path: {setting['name']} seed {seed}, {frames} frames, views of {m}")
                    back = J.read_path_file(path, frames)
                    if sorted(back) != sorted(info["views"]):
                        raise fc.StepFailed(f"{m} {setting['name']}: the path file lists other views than the run")
                    out[m][setting["name"]][str(seed)] = _rel(ctx, path)
            print(f"  {m}: paths for {len(out[m])} setting(s), {len(info['views'])} views")
        return {"paths": out, "frames": frames}
    return Stage("paths", guarded(fn), "per mesh, setting and path seed: the camera path of every held-out view, as path files")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        limit = float(CFG["estimate_limit_minutes"])
        arms = len(ARM_ORDER)
        rounds = int(ctx.p["warmup"]) + int(ctx.p["repeats"])
        formula = {"meshes": len(ctx.out["order"]), "arms": arms, "frames": FRAMES, "passes": 2, "rounds": rounds,
                   "views_per_mesh": "every held-out view (108 per mesh)" if ctx.mode == "full" else len(ctx.out["meshes"][ctx.out["order"][0]]["views"]),
                   "settings": len(SETTINGS), "seeds_candidates": list(ctx.p["seeds"])}
        if ctx.mode != "full":
            note = {"mode": ctx.mode, "formula": formula,
                    "note": "the quick run writes quick_rates.json in its summary; the full run scales from it"}
            (ctx.stage_dir / "estimate.json").write_text(json.dumps(note, indent=1), encoding="utf-8")
            return {"estimate": _rel(ctx, ctx.stage_dir / "estimate.json"), "seeds_used": [int(CFG["base_seed"])]}
        rates_path = fc.output_root(IDEA, "quick") / "quick_rates.json"
        r = json.loads(rates_path.read_text(encoding="utf-8")) if rates_path.is_file() else {}
        if not (r.get("complete") is True and float(r.get("timing_s_per_frame", 0.0)) > 0.0):
            raise Incomplete("unknown: no completed quick run to scale the time estimate from (rule 14); run "
                             "run_all.bat --quick first. Nothing is estimated, so the full run stops here")
        all_seeds = [int(x) for x in ctx.p["seeds"]]
        proj = _projection(r, {m: len(ctx.out["meshes"][m]["views"]) for m in ctx.out["order"]}, all_seeds)
        m3, m1, seeds_used = proj["full_minutes_three_seeds"], proj["full_minutes_one_seed"], proj["seeds_used"]
        if m1 > float(CFG["estimate_limit_minutes"]):
            raise Incomplete(f"LOUD: the full run is estimated at {m1:.0f} min with seed {CFG['base_seed']} alone, over the "
                             f"{CFG['estimate_limit_minutes']:.0f} min limit (3 hours). Not started; the owner decides (rule 16). "
                             "Scaled from the quick run: a lower bound (larger meshes draw longer).")
        est = {"formula": formula, "scaled_from": str(rates_path), **proj,
               "note": "scaled from the quick mesh (T100k_1) to every mesh: a lower bound, larger tiers draw longer",
               "network_device": "gpu_compute_shader"}
        path = ctx.stage_dir / "estimate.json"
        path.write_text(json.dumps(est, indent=1), encoding="utf-8")
        print(f"  estimate: full run {m3:.0f} min with seeds {all_seeds}, {m1:.0f} min with seed {CFG['base_seed']} "
              f"(limit {CFG['estimate_limit_minutes']}); seeds used: {seeds_used}")
        return {"estimate": _rel(ctx, path), "seeds_used": seeds_used}
    return Stage("estimate", guarded(fn), "full run: the time estimate scaled from the quick run; 3 seeds if 3 hours or less")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        seeds_used = [int(s) for s in ctx.out["seeds_used"]]
        runs: Dict[str, Any] = {}
        weights = {m: fc.REPO / CFG["weights_149"][m]["path"] for m in ctx.out["order"]}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            for setting in SETTINGS:
                if setting["name"] not in ctx.p["settings"]:
                    continue
                for seed in _seeds_for(setting, seeds_used):
                    free = shutil.disk_usage(ctx.stage_dir).free / GIB
                    if free < float(CFG["min_free_gb"]):
                        raise Incomplete(f"{m}: {free:.1f} GB free, below min_free_gb {CFG['min_free_gb']}; the run is INCOMPLETE")
                    folder = ctx.stage_dir / m / f"{setting['name']}_seed{seed}"
                    folder.mkdir(parents=True, exist_ok=True)
                    rows_file = folder / "view_rows.txt"
                    rows_file.write_text("".join(f"{v}\n" for v in info["views"]), encoding="utf-8")
                    prefix = folder / "run"
                    pathfile = ctx.root / ctx.out["paths"][m][setting["name"]][str(seed)]
                    args = [TOOL, "--mode", "time", *_tool_common(info), "--poses",
                            str(fc.REPO / SRC["idea95_root"] / "05_costs" / m / "poses.csv"), "--rows", str(rows_file),
                            "--out", str(prefix), "--frames", str(FRAMES), "--path-file", str(pathfile),
                            "--warmup", str(int(ctx.p["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                            "--order-seed", str(int(CFG["order_seed"])), "--zone-deg", str(CFG["zone_deg"]),
                            "--shells-per-octave", str(CFG["shells_per_octave"]), "--slots", str(int(CFG["slots"])),
                            "--verify-every", str(int(CFG["verify_every"])), "--verify-mod", str(int(CFG["verify_mod"])),
                            "--fallback-limit", str(int(CFG["fallback_limit"])), "--warm-cycles", str(WARM_CYCLES),
                            "--audit-stride", str(int(CFG["audit_stride"])),
                            "--arm", "whole=whole", "--arm", "live=live", "--arm", "live_b=live",
                            "--arm", f"v2=v2:{weights[m]}", "--arm", f"v3=v3:{weights[m]}"]
                    if CFG["allow_battery"]:
                        args.append("--allow-battery")
                    t0 = time.perf_counter()
                    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3, 5))
                    seconds = time.perf_counter() - t0
                    if proc.returncode == 3:
                        raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
                    if proc.returncode == 5:
                        raise Incomplete(f"{m}: BLOCKED: the GL context cannot run the compute passes or the indirect count draw")
                    header, arm_info, rows = J.read_time_csv(Path(f"{prefix}_time.csv"))
                    problem = renderer_problem(header, CFG["renderer_required"])
                    if problem:
                        raise Incomplete(f"{m}: {problem}; the GPU must be the RTX 3080")
                    want = {"frames": FRAMES, "warmup": int(ctx.p["warmup"]), "repeats": int(ctx.p["repeats"]),
                            "warm_cycles": WARM_CYCLES, "host_decide_reps": J.HOST_DECIDE_REPS,
                            "order_seed": int(CFG["order_seed"]), "slots": int(CFG["slots"]),
                            "verify_every": int(CFG["verify_every"]), "net_precision": "fp32",
                            "net_device": "gpu_compute_shader", "path": "file"}
                    bad = [f"{k} is {header.get(k)!r}, expected {v}" for k, v in want.items() if header.get(k) != str(v)]
                    if header.get("power") != "ac" and not CFG["allow_battery"]:
                        bad.append("the run was not on AC power")
                    if bad:
                        raise fc.StepFailed(f"{m} {setting['name']} seed {seed}: time.csv header: " + "; ".join(bad))
                    for arm in J.ARMS:
                        J.column(rows, arm, info["views"], "cold_ns")  # every arm has a row on every view
                    key = f"{m}|{setting['name']}|{seed}"
                    runs[key] = {"mesh": m, "setting": setting["name"], "seed": seed,
                                 "time": _rel(ctx, Path(f"{prefix}_time.csv")),
                                 "samples": _rel(ctx, Path(f"{prefix}_samples.csv")), "views": info["views"],
                                 "wall_seconds": round(seconds, 2), "renderer": header.get("renderer"),
                                 "arms": arm_info, "header_ok": True}
                    print(f"  {m} {setting['name']} seed {seed}: {len(info['views'])} views in {seconds:.0f} s")
        return {"runs": runs, "seeds_timed": seeds_used}
    return Stage("timing", guarded(fn), "per mesh, setting and seed: whole, live, live again (A/A), V2 and V3; GPU timer "
                                        "queries; the same path and rounds for every arm")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds_used = [int(s) for s in ctx.out["seeds_used"]]
        base = int(CFG["base_seed"])
        B = CFG["bootstrap"]
        level, resamples, bseed = float(B["level"]), int(B["resamples"]), int(B["seed"])
        frames = float(FRAMES)
        per: Dict[str, Any] = {}
        for key, rec in ctx.out["runs"].items():
            _, _, rows = J.read_time_csv(ctx.root / rec["time"])
            views = rec["views"]
            samples = J.read_samples_csv(ctx.root / rec["samples"])
            arms: Dict[str, Any] = {}
            for a, raw in J.run_arms(rows, views, FRAMES).items():
                arms[a] = {"cost_ns": raw["cost_ns"].tolist(), "runs_per_frame": raw["runs_per_frame"].tolist(),
                           "hit_rate": raw["hit_rate"].tolist(), "holes": raw["holes"], "visible": raw["visible"],
                           "decide_ns_mean": raw["decide_ns_mean"], "submit_ns_mean": raw["submit_ns_mean"]}
            per[key] = {"mesh": rec["mesh"], "setting": rec["setting"], "seed": rec["seed"], "views": views,
                        "tier": ctx.out["meshes"][rec["mesh"]]["tier"], "arms": arms,
                        "samples": {a: {"decide_ns": [s["host_decide_ns"] for s in samples if s["arm"] == a],
                                        "frame_ns": [max(0.5 * (s["cold_ns"] + s["warm_ns"]), s["host_submit_ns"]) + s["host_decide_ns"]
                                                     for s in samples if s["arm"] == a]} for a in ("v2", "v3", "live", "whole")}}

        def cost(key: str, arm: str) -> np.ndarray:
            return np.asarray(per[key]["arms"][arm]["cost_ns"], np.float64)

        # Per setting and tier, the base seed: gains, A/A, runs, holes; spread over the other seeds.
        rows_out: List[Dict[str, Any]] = []
        problems: List[str] = []  # reserved for checks that block a full run
        missing: List[str] = []
        for setting in ctx.p["settings"]:
            for tier, all_meshes in TIERS.items():
                meshes = [m for m in all_meshes if m in ctx.out["order"]]  # quick: only the quick mesh
                if not meshes:
                    continue
                keys = {m: f"{m}|{setting}|{base}" for m in meshes}
                if any(k not in per for k in keys.values()):
                    missing += [f"{tier}|{setting}|{m}" for m in meshes if keys[m] not in per]
                    continue
                arm_by = {a: {m: cost(keys[m], a) for m in meshes} for a in ("whole", "live", "live_b", "v2", "v3")}
                rec: Dict[str, Any] = {"setting": setting, "tier": tier, "meshes": meshes, "seed": base}
                for v in ("v2", "v3"):
                    g, lo, hi = J.tier_gain(arm_by[v], arm_by["whole"], resamples, bseed, level)
                    rec[f"{v}_gain_pct"], rec[f"{v}_lo"], rec[f"{v}_hi"] = g, lo, hi
                    rec[f"{v}_runs_per_frame"] = float(np.mean([np.mean(per[keys[m]]["arms"][v]["runs_per_frame"]) for m in meshes]))
                    rec[f"{v}_hit_rate"] = float(np.mean([np.mean(per[keys[m]]["arms"][v]["hit_rate"]) for m in meshes]))
                    holes = sum(per[keys[m]]["arms"][v]["holes"] for m in meshes)
                    vis = sum(per[keys[m]]["arms"][v]["visible"] for m in meshes)
                    rec[f"{v}_hole_share"] = holes / vis if vis else float("nan")
                aa, hw = J.aa_ratio(arm_by["live"], arm_by["live_b"], resamples, bseed, level)
                rec["aa_ratio"], rec["aa_halfwidth"] = aa, hw
                rec["aa_abs_error"] = abs(aa - 1.0)
                rec["aa_ok"] = bool(abs(aa - 1.0) <= float(CFG["aa_ratio_max"]) and hw <= float(CFG["aa_half_width_max"]))
                rec["rows_missing"] = 0
                rec["whole_gain_vs_live_pct"] = J.tier_gain(arm_by["live"], arm_by["whole"], resamples, bseed, level)[0]
                # the other seeds of a teleport setting: the spread of each variant's tier gain
                spread: Dict[str, List[float]] = {}
                for seed in seeds_used:
                    if seed == base or not any(s["name"] == setting and s["seeded"] for s in SETTINGS):
                        continue
                    ks = {m: f"{m}|{setting}|{seed}" for m in meshes}
                    if any(k not in per for k in ks.values()):
                        continue
                    for v in ("v2", "v3"):
                        spread.setdefault(v, []).append(J.tier_gain({m: cost(ks[m], v) for m in meshes},
                                                                    {m: cost(ks[m], "whole") for m in meshes},
                                                                    resamples, bseed, level)[0])
                rec["seed_spread"] = {v: [min(x), max(x)] for v, x in spread.items() if x}
                # per mesh
                rec["meshes_detail"] = {}
                for m in meshes:
                    k = keys[m]
                    rec["meshes_detail"][m] = {v: J.bootstrap_gain(cost(k, v), cost(k, "whole"), resamples, bseed, level)
                                               for v in ("v2", "v3")}
                rows_out.append(rec)
        if ctx.mode == "full" and len({r["tier"] for r in rows_out}) < len(TIERS):
            problems.append("some tiers have no complete run")

        # Break-even: per mesh, the network runs per frame at which V2 / V3 cost as much as the whole mesh (all settings, base seed).
        breakeven: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            ks = [k for k in per if per[k]["mesh"] == m and per[k]["seed"] == base]
            if not ks:
                continue
            whole_us = float(np.mean([np.mean(cost(k, "whole")) for k in ks]) / 1000.0)
            breakeven[m] = {"whole_us": whole_us}
            for v in ("v2", "v3"):
                x = np.concatenate([per[k]["arms"][v]["runs_per_frame"] for k in ks])
                y = np.concatenate([cost(k, v) for k in ks]) / 1000.0
                breakeven[m][v] = J.break_even_runs(y, x, whole_us)
                breakeven[m][f"{v}_points"] = int(x.size)

        # Break-even speed: with no teleport, the speed where the tier gain crosses 0 (log-linear interpolation).
        speed_be: Dict[str, Any] = {}
        for tier in TIERS:
            if not any(r["tier"] == tier for r in rows_out):
                continue  # a tier this run did not time
            for v in ("v2", "v3"):
                pts = [(sp["speed_deg"], next((r[f"{v}_gain_pct"] for r in rows_out if r["tier"] == tier and r["setting"] == sp["name"]), None))
                       for sp in SETTINGS if not sp["teleport_every"] and sp["name"] in ctx.p["settings"]]
                value, note = J.speed_break_even(pts)
                speed_be.setdefault(tier, {})[v] = {"deg_per_frame": value, "note": note}

        # Percentiles of the per-frame host decision time and frame time, base seed, every arm of interest, pooled per tier.
        pct_out: Dict[str, Any] = {}
        for setting in ctx.p["settings"]:
            for tier, meshes in TIERS.items():
                for v in ("v2", "v3"):
                    d = [x for m in meshes if f"{m}|{setting}|{base}" in per for x in per[f"{m}|{setting}|{base}"]["samples"][v]["decide_ns"]]
                    f = [x for m in meshes if f"{m}|{setting}|{base}" in per for x in per[f"{m}|{setting}|{base}"]["samples"][v]["frame_ns"]]
                    if d:
                        pct_out.setdefault(setting, {}).setdefault(tier, {})[v] = {"decide_ns": J.percentiles(d),
                                                                                   "frame_ns": J.percentiles(f)}

        scores = {"rows": rows_out, "breakeven_runs_per_frame": breakeven, "breakeven_speed_deg": speed_be,
                  "percentiles": pct_out, "problems": problems, "missing": missing,
                  "per_run": {k: {"arms": {a: {kk: vv for kk, vv in v.items() if kk in ("hit_rate", "runs_per_frame")}
                                           for a, v in r["arms"].items()}} for k, r in per.items()}}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        if missing and ctx.mode == "full":
            raise Incomplete(f"BLOCKED: {len(missing)} tier-setting-mesh rows are missing, e.g. {missing[:3]}")
        return {"scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per setting and tier: the gain of V2 and V3 against the whole mesh with 95 % "
                                       "bootstrap ranges, the A/A control, hit rates, network runs, break-even, percentiles")


def _write_quick_rates(ctx: Context, scores: Dict[str, Any]) -> Dict[str, Any]:
    """The quick run's measured per-frame time and start-up, for the full run's estimate (and the projection printed here)."""
    runs = list(ctx.out["runs"].values())
    frames_sim = 0.0
    wall = 0.0
    for rec in runs:
        views = len(rec["views"])
        frames_sim += views * len(ARM_ORDER) * (int(ctx.p["warmup"]) + int(ctx.p["repeats"])) * FRAMES * (1 + WARM_CYCLES)
        wall += float(rec["wall_seconds"])
    start = float(ctx.out["startup_seconds"])  # measured by the tool stage (the same-as-149 check's dump run)
    per_frame = max(wall - start * len(runs), 0.0) / max(frames_sim, 1.0)
    rates = {"complete": True, "timing_s_per_frame": per_frame, "tool_start_s": start,
             "tool_start_source": "measured by the same-as-149 check (tool stage)",
             "quick_frames_simulated": frames_sim, "quick_wall_seconds": wall,
             "note": "measured on the quick mesh only; the timing is the tool's own calls, the host work inside them"}
    (ctx.root / "quick_rates.json").write_text(json.dumps(rates, indent=1), encoding="utf-8")
    return rates


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
        rows = scores["rows"]
        # One decision row per tier: the worst A/A control over its settings, and the rows missing in it.
        decide_rows = []
        for tier in TIERS:
            tr = [r for r in rows if r["tier"] == tier]
            if not tr:
                continue
            decide_rows.append({"unit": tier, "aa_abs_error": float(np.max([r["aa_abs_error"] for r in tr])),
                                "aa_halfwidth": float(np.max([r["aa_halfwidth"] for r in tr])),
                                "rows_missing": sum(1 for m in scores["missing"] if m.startswith(f"{tier}|"))})
        expected = len(TIERS) if ctx.mode == "full" else len(decide_rows)
        result = GATE_SPEC.evaluate(decide_rows, expected=expected)
        rates = _write_quick_rates(ctx, scores) if ctx.mode != "full" else None
        if rates is not None:
            proj = _projection(rates, _full_view_counts(), [int(x) for x in CFG["seeds"]])
            est_path = ctx.root / ctx.out["estimate"]
            est = json.loads(est_path.read_text(encoding="utf-8"))
            est["projection_from_this_quick_run"] = {**proj, "views_per_mesh": "all held-out views (108)",
                                                     "scaled_from": "quick_rates.json of this run",
                                                     "note": "a lower bound: larger tiers draw longer"}
            est_path.write_text(json.dumps(est, indent=1), encoding="utf-8")
            print(f"  full-run projection from this quick run: {proj['full_minutes_one_seed']:.0f} min with seed "
                  f"{CFG['base_seed']}, {proj['full_minutes_three_seeds']:.0f} min with three seeds (seeds used: {proj['seeds_used']})")
        lines = _summary_lines(ctx, scores, rows, rates)
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:14]))
        for r in decide_rows:
            ctx.metrics[f"aa_abs_error_{r['unit']}"] = round(r["aa_abs_error"], 6)
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the timing-usability decision (GateSpec: a measurement)")


def _pct(x: float) -> str:
    return "n/a" if x is None or not np.isfinite(x) else f"{x:+.1f} %"


def _summary_lines(ctx: Context, scores: Dict[str, Any], rows: List[Dict[str, Any]], rates: Optional[Dict[str, Any]]) -> List[str]:
    pred = CFG["precheck_predicted"]
    lines = [f"# {IDEA.name} - measurement summary ({ctx.mode} run)", "",
             f"gate: {GATE}", "", DECLARED, "",
             "Gains are % of the whole-mesh frame time (positive = faster than the whole mesh). Each cell: the gain with its "
             "95 % bootstrap range over the held-out views, then the pre-check's predicted gain in brackets. Network runs and hit "
             "rates are per frame (cold and warm passes averaged). Synthetic camera paths: a constant turn about the rig at the "
             "stated speed, with random jumps every N frames (seeded). Measurement only.", "",
             "## Gain against the whole mesh (base seed)", "",
             "| setting | tier | V2 gain [95 % range] (pre-check) | V3 gain [95 % range] (pre-check) | V2 runs/frame (pre-check) | "
             "V3 runs/frame (pre-check) | V2 hit rate | V3 hit rate | A/A ratio (half-width) | A/A |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        p = pred.get(r["setting"], {})
        pg = p.get("gain_pct", {}).get(r["tier"], {})
        pr = p.get("network_runs_per_frame", {}).get(r["tier"], {})
        lines.append(
            f"| {r['setting']} | {r['tier']} | {_pct(r['v2_gain_pct'])} [{_pct(r['v2_lo'])}, {_pct(r['v2_hi'])}] "
            f"({_pct(pg.get('v2', float('nan')))}) | {_pct(r['v3_gain_pct'])} [{_pct(r['v3_lo'])}, {_pct(r['v3_hi'])}] "
            f"({_pct(pg.get('v3', float('nan')))}) | {r['v2_runs_per_frame']:.3f} ({pr.get('v2', float('nan')):.2f}) | "
            f"{r['v3_runs_per_frame']:.3f} ({pr.get('v3', float('nan')):.2f}) | {100 * r['v2_hit_rate']:.1f} % | "
            f"{100 * r['v3_hit_rate']:.1f} % | {r['aa_ratio']:.5f} ({100 * r['aa_halfwidth']:.3f} %) | "
            f"{'ok' if r['aa_ok'] else 'NOT TRUSTWORTHY'} |")
    lines += ["", "## Break-even: network runs per frame at which the variant costs as much as the whole mesh (fit over every "
                  "setting and view of the mesh)", "",
              "| mesh | whole us/frame | V2 break-even (pre-check) | V3 break-even (pre-check) | points |", "|---|---:|---:|---:|---:|"]
    for m, b in scores["breakeven_runs_per_frame"].items():
        pb = CFG["precheck_breakeven_runs_per_frame"].get(m, {})
        lines.append(f"| {m} | {b['whole_us']:.1f} | {b['v2']:.3f} ({pb.get('v2', float('nan')):.3f}) | "
                     f"{b['v3']:.3f} ({pb.get('v3', float('nan')):.3f}) | {b['v2_points']} |")
    lines += ["", "## Break-even speed with no jumps (deg per frame where the gain crosses 0; interpolated)", "",
              "| tier | V2 | V3 | pre-check V2 | pre-check V3 |", "|---|---:|---:|---|---|"]
    bs = CFG["precheck_breakeven_speed_deg_per_frame"]["no_teleport"]
    for i, tier in enumerate(TIERS):
        sp = scores["breakeven_speed_deg"].get(tier)
        if sp is None:
            lines.append(f"| {tier} | not in this run | not in this run | {bs['v2'][i]} | {bs['v3'][i]} |")
            continue
        cell = {v: (f"{sp[v]['deg_per_frame']:.3f}" if sp[v]["deg_per_frame"] is not None else f"none ({sp[v]['note']})")
                for v in ("v2", "v3")}
        lines.append(f"| {tier} | {cell['v2']} | {cell['v3']} | {bs['v2'][i]} | {bs['v3'][i]} |")
    lines += ["", "## Per-frame host decision time and frame time (p50 / p95 / p99, ns, base seed, pooled over the tier's meshes)", "",
              "| setting | tier | V2 decide | V2 frame | V3 decide | V3 frame |", "|---|---|---|---|---|---|"]
    for setting, tiers in scores["percentiles"].items():
        for tier, d in tiers.items():
            cells = []
            for v in ("v2", "v3"):
                if v in d:
                    dd, ff = d[v]["decide_ns"], d[v]["frame_ns"]
                    cells += [f"{dd['p50']:.0f} / {dd['p95']:.0f} / {dd['p99']:.0f}", f"{ff['p50']:.0f} / {ff['p95']:.0f} / {ff['p99']:.0f}"]
                else:
                    cells += ["n/a", "n/a"]
            lines.append(f"| {setting} | {tier} | " + " | ".join(cells) + " |")
    if any(r["seed_spread"] for r in rows):
        lines += ["", "## Other path seeds (teleport settings): the spread of each tier gain", "",
                  "| setting | tier | V2 min..max | V3 min..max |", "|---|---|---|---|"]
        for r in rows:
            if r["seed_spread"]:
                s2 = r["seed_spread"].get("v2", [float("nan"), float("nan")])
                s3 = r["seed_spread"].get("v3", [float("nan"), float("nan")])
                lines.append(f"| {r['setting']} | {r['tier']} | {s2[0]:+.1f} .. {s2[1]:+.1f} % | {s3[0]:+.1f} .. {s3[1]:+.1f} % |")
    if rates is not None:
        lines += ["", "## Quick run: the full-run projection", "",
                  f"measured {rates['timing_s_per_frame'] * 1e6:.2f} us per simulated frame on the quick mesh; the projection is in "
                  "the full run's estimate.json (scaled from this quick run; a lower bound)."]
    lines += ["", "## Notes", "",
              "- Measurement only. A cache's gain is reported, never passed or failed. The decision is the timing's usability.",
              "- Holes (visible parts a variant did not draw) are reported only (`hole_share` in scores.json), never a criterion.",
              "- Network: every network runs in the compute shader on the RTX 3080; no CPU network work (cpu_network_work is empty).",
              "- Quick runs time one mesh with few rounds: wiring and the estimate only, never a result.", ""]
    return lines


PARAMS = Params(
    common=dict(config=CFG, mesh_names=CFG["meshes"],
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"], CFG["frozen_tool"]]}),
    full=dict(views=0, seeds=CFG["seeds"], settings=SETTING_NAMES, warmup=int(CFG["warmup"]), repeats=int(CFG["repeats"])),
    quick=dict(views=int(CFG["quick"]["views"]), seeds=CFG["quick"]["seeds"], settings=CFG["quick"]["settings"],
               warmup=int(CFG["quick"]["warmup"]), repeats=int(CFG["quick"]["repeats"]), mesh_names=[CFG["quick"]["mesh"]]),
)

STAGES = [source_stage(), tool_stage(), paths_stage(), estimate_stage(), timing_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()
