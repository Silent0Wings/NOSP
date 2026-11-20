"""
Idea 171 (scene visibility caches, fixed): the owner's scene test of idea 149's caches (v3 table, v2 onion, onion4 tuned),
each object of idea 166's scene deciding its parts with the camera in its own frame. Rebuilt from idea 167 after its
tool fault (the cull read another mesh's part table; see README "What was wrong in idea 167"). The arms are judged apart
against per-object frustum culling (the strongest baseline) and draw-everything, on the walk-through mix, at three
scene sizes, three seeds. Holes (wrongly hidden parts and pixels) are reported, never judged.

Stages (the pipeline engine of playground/_shared):

    source     the pins; the scene manifest and layouts (sizes, objects, triangles); the scene and path text files,
               the mesh tables per seed (rig, unit, network); the camera speed of each path (degrees per frame)
    tool       the native tool at its pin (binary, source, shaders); its selfcheck and scene selfcheck (the RTX 3080);
               the mixed-scene check (failure = ERROR) and the drawn-pixel check (reported)
    estimate   the plan of every run; the full-run minutes from the quick run's measured rates and fixed costs; the
               shrink order (rounds first, then paths) when over the target; ESTIMATE_MIN printed as one line
    timing     per run (size, path set, path, seed): the tool's scene mode, all six arms in shuffled rounds
    score      ratios per run, the gate's per-arm cells (95 % bootstrap over paths, worst seed), the A/A control, the
               conditional table, the stats per run (objects, parts, triangles, network runs, hits, holes)
    summary    gate_summary.md; reported_arms.json (gated = the fastest passing cache arm); breakdown.json; the pixel
               check's numbers; the GateSpec decision (full run)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
  python scripts/run_flow.py --help

A quick run (S10, the walk-through and slow sets, one seed) checks the wiring, the A/A control and the measured rates
for the estimate; it is never a result and ends INCOMPLETE. A full run needs the quick run first (its measured rates).
Plan: .ignore/implementation/plan_scene_visibility_caches_fixed.md. No network runs in the timed path on the CPU: the
networks are idea 149's, on the GPU in the tool.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# The GPU tools need the discrete GPU (PLAYGROUND_RULES.md: the flow checks the renderer is the RTX 3080).
os.environ.setdefault("NvOptimusEnablement", "1")
os.environ.setdefault("AmdPowerXpressRequestHighPerformance", "1")

import time  # noqa: E402

import flow_common as fc  # type: ignore # noqa: E402
import flow_math as F  # noqa: E402
import scene_layout as L  # noqa: E402
import scene_text as T  # noqa: E402
import reported_arms as RA  # type: ignore # noqa: E402
import breakdown as BD  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from guard_report import GuardReport  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from cpu_network_rule import refuse_cpu_training_env  # noqa: E402

CONFIG_NAME = "scene_visibility_caches_fixed.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
SCENE_DIR = fc.REPO / CFG["scene_dir"]
ARMS: List[str] = list(CFG["arms"])
CACHE_ARMS: List[str] = list(CFG["cache_arms"])
BASE_DRAW, BASE_FRUSTUM = "draw_all", "obj_frustum"
SIZES: List[str] = list(CFG["sizes"])
RENDERER = CFG["renderer_required"]
QUICK_RATES = fc.REPO / "playground" / "_output" / IDEA.name / "quick" / "quick_rates.json"
WEIGHTS = "playground/_output/149_gpu_resident_visibility/full/05_export/{mesh}/seed{seed}_all.x149net"
LIMIT_MIN = float(CFG["estimate_limit_minutes"])
TARGET_MIN = float(CFG["estimate_target_minutes"])
DECLARED = ("DECLARED by the owner's scene-test answers (owner_decisions items 159 (o) and 161-167): each cache arm is its "
            "own verdict unit; at least one cache arm passes. Holes are reported only.")
GATE_SPEC = GateSpec(
    quantifier="any", unit="cache arm",
    criteria=(Criterion("med_draw_all", "<", 1.0), Criterion("hi_draw_all", "<", 1.0),
              Criterion("med_obj_frustum", "<", 1.0), Criterion("hi_obj_frustum", "<", 1.0)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(CACHE_ARMS),
    model_scored=False,
    baseline="per-object frustum culling (obj_frustum, the strongest of the baselines at every size) and draw everything "
             "(draw_all), same tool, same device path, every cost of the cache inside the timed frame",
    min_views_full=9, min_seeds_full=3,
    notes="an arm passes when at every size, on the walk-through mix, the median over paths is below 1 and the 95 % "
          "bootstrap upper end is below 1 against each baseline, worst of the 3 seeds. The A/A control gates the whole run "
          "(INCOMPLETE), not an arm. Holes are reported, never a criterion. Slow, fast and in-place paths are conditional "
          "results only.")


def guarded(fn):
    """A ValueError from a pure rule ends the stage as StepFailed, so the run writes a verdict, not a traceback."""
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


def _sets(mode: str) -> Dict[str, List[str]]:
    return dict(CFG["quick"]["sets"]) if mode == "quick" else dict(CFG["sets"])


def _sizes(mode: str) -> List[str]:
    return list(CFG["quick"]["sizes"]) if mode == "quick" else SIZES


def _seeds(mode: str) -> List[int]:
    return [int(s) for s in (CFG["quick"]["seeds"] if mode == "quick" else CFG["seeds"])]


def _rounds(mode: str) -> int:
    return int(CFG["rounds_total"])


def _plan(mode: str, triangles: Dict[str, int], frames_per: Dict[str, int], fixed_s: float) -> Dict[str, Any]:
    """Every run of this mode: size, path set, path, seed. The arms, the rounds (warm-up + timed), the fixed cost per run."""
    sizes = _sizes(mode)
    runs = [[s, name, path, seed] for s in sizes for name, paths in _sets(mode).items() for path in paths
            for seed in _seeds(mode)]
    return {"sizes": {s: {"frames": int(frames_per[s]), "triangles": int(triangles[s])} for s in sizes},
            "runs": runs, "arms": ARMS, "rounds": _rounds(mode), "warmup": int(CFG["warmup"]), "fixed_s": float(fixed_s)}


def _rates_by_size(rates_s10: Dict[str, float], triangles: Dict[str, int]) -> Dict[str, Dict[str, float]]:
    """Each arm's quick frame time scaled by the scene's triangle total (every size holds the same objects per triangle
    of the layout, so the object count scales the same way; the scaling is a projection, the full run measures)."""
    base = float(triangles["S10"])
    return {arm: {s: rates_s10[arm] * float(triangles[s]) / base for s in triangles} for arm in rates_s10}


def _read_run(path: Path) -> Dict[str, Any]:
    """The meta lines and the timed rows of one tool CSV."""
    meta: Dict[str, str] = {}
    body = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if "=" in line:
                k, v = line[1:].split("=", 1)
                meta[k.strip()] = v.strip()
        else:
            body.append(line)
    return {"meta": meta, "rows": list(csv.DictReader(body))}


def _read_stats(path: Path) -> Dict[str, Dict[str, float]]:
    """The stats file: one row per arm (per-frame averages; -1 where not applicable)."""
    body = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    out: Dict[str, Dict[str, float]] = {}
    for row in csv.DictReader(body):
        out[row["arm"]] = {k: float(v) for k, v in row.items() if k != "arm"}
    return out


def _run_key(size: str, name: str, path: str, seed: int) -> str:
    return f"{size}_{name}_{path}_seed{seed}"


# -- stages ---------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check(CFG["pins"])
        sizes: Dict[str, Dict[str, Any]] = {}
        scene_files: Dict[str, Dict[str, Any]] = {}
        speed: Dict[str, Dict[str, float]] = {}
        for s in ctx.p["sizes"]:
            lay = L.read_layout(SCENE_DIR / f"{s}.json")
            sizes[s] = {"objects": int(lay["objects_n"]), "triangles": int(lay["triangles_total"]),
                        "layout_sha256": lay["sha256"]}
            scene = T.write_scene_text(s, build=SCENE_DIR, out=ctx.stage_dir)
            paths = T.write_path_texts(s, build=SCENE_DIR, out=ctx.stage_dir)
            names = {p.name.split(".")[1]: p for p in paths}
            scene_files[s] = {"scene": _rel(ctx, scene), "paths": {n: _rel(ctx, p) for n, p in names.items()}}
            speed[s] = {}
            for n, p in names.items():
                frames = [line.split() for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
                speed[s][n] = round(F.mean_turn_deg([[float(v) for v in f] for f in frames]), 4)
        # One mesh table per seed: the nine meshes (scene order), each with its rig centre, unit radius and network.
        man = json.loads((SCENE_DIR / "scene_manifest.json").read_text(encoding="utf-8"))
        lay0 = L.read_layout(SCENE_DIR / f"{ctx.p['sizes'][0]}.json")
        tables: Dict[str, str] = {}
        for seed in _seeds(ctx.mode):
            lines = [f"# idea 171 mesh table, seed {seed}: index path max_group rig_x rig_y rig_z unit network"]
            for k, name in enumerate(CFG["meshes_pool"]):
                pool = man["pool"][name]
                weights = WEIGHTS.format(mesh=name, seed=seed)
                if weights not in CFG["pins"]:
                    raise fc.StepFailed(f"the network {weights} is not pinned")
                rig = " ".join(f"{float(v):.9g}" for v in pool["rig_centre"])
                lines.append(f"{k} {lay0['pool'][name]['path']} {int(CFG['max_group'])} {rig} "
                             f"{float(pool['unit_radius']):.9g} {weights}")
            p = ctx.stage_dir / f"meshes_seed{seed}.txt"
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            tables[str(seed)] = _rel(ctx, p)
        print("  scene sizes: " + ", ".join(f"{s} {v['objects']} objects {v['triangles']} triangles"
                                           for s, v in sizes.items()))
        return {"sizes": sizes, "scene_files": scene_files, "path_speed_deg": speed, "meshes": tables,
                "pins_checked": len(CFG["pins"])}
    return Stage("source", guarded(fn), "the pins; the scene sizes; the scene, path and mesh table files; path speeds")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        for rel, want in (CFG["tool_source_pin"], *CFG["tool_shader_pins"].items()):
            if fc.sha256_file(fc.REPO / rel) != want:
                raise fc.StepFailed(f"{rel} changed since the tool was pinned")
        fc.run([TOOL, "--mode", "selfcheck"], cwd=fc.REPO, log=ctx.stage_dir / "self_check.log")
        fc.run([TOOL, "--mode", "scene_selfcheck"], cwd=fc.REPO, log=ctx.stage_dir / "scene_self_check.log")
        for name in ("self_check.log", "scene_self_check.log"):
            text = (ctx.stage_dir / name).read_text(encoding="utf-8")
            if RENDERER not in text:
                raise fc.StepFailed(f"{name}: the renderer is not the {RENDERER}")
        # The checks of "from one mesh to many" (untimed): S10 (several meshes in one scene) on the first walk-through
        # path and the first seed's mesh table. The mixed check must find no difference; the pixel check is reported.
        seed = int(_seeds(ctx.mode)[0])
        path_name = _sets(ctx.mode)[CFG["walk_set"]][0]
        scene = ctx.root / ctx.out["scene_files"]["S10"]["scene"]
        ptxt = ctx.root / ctx.out["scene_files"]["S10"]["paths"][path_name]
        mesh_table = ctx.root / ctx.out["meshes"][str(seed)]
        common = ["--scene", scene, "--path", ptxt, "--meshes", mesh_table, "--frames", str(CFG["check_frames"]),
                  "--zone-deg", str(CFG["zone_deg_v2"]), "--slots", str(CFG["slots_v3"])]
        mixed_log = ctx.stage_dir / "mixed_check.log"
        fc.run([TOOL, "--mode", "scene_mixed_selfcheck", *common, "--arms", ",".join(CACHE_ARMS),
                "--min-frames", str(CFG["check_min_frames"])], cwd=fc.REPO, log=mixed_log)
        try:
            mixed = F.parse_mixed_check(mixed_log.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise fc.StepFailed(f"mixed check: {exc}") from exc
        if mixed["differing"] != 0 or mixed["object_frames"] < 1:
            raise fc.StepFailed(f"mixed check: {mixed['differing']} differing object-frames of {mixed['object_frames']}")
        pix_log = ctx.stage_dir / "pixel_check.log"
        pix_prefix = ctx.stage_dir / f"holes_S10_{path_name}_seed{seed}"
        fc.run([TOOL, "--mode", "drawn_pixels_selfcheck", *common, "--arms", ",".join(CACHE_ARMS), "--out", pix_prefix],
               cwd=fc.REPO, log=pix_log)
        try:
            pixels = F.parse_pixel_check(pix_log.read_text(encoding="utf-8"), CACHE_ARMS)
        except ValueError as exc:
            raise fc.StepFailed(f"pixel check: {exc}") from exc
        (ctx.stage_dir / "pixel_check.json").write_text(json.dumps({"size": "S10", "path": path_name, "seed": seed,
                                                                    "arms": pixels, "mixed": mixed}, indent=1),
                                                       encoding="utf-8")
        return {"tool": CFG["tool"], "tool_sha256": CFG["tool_sha256"],
                "self_check": _rel(ctx, ctx.stage_dir / "self_check.log"),
                "scene_self_check": _rel(ctx, ctx.stage_dir / "scene_self_check.log"),
                "mixed_check": mixed, "mixed_check_log": _rel(ctx, mixed_log),
                "pixel_check": pixels, "pixel_check_path": path_name, "pixel_check_seed": seed,
                "pixel_check_json": _rel(ctx, ctx.stage_dir / "pixel_check.json")}
    return Stage("tool", guarded(fn), "the native tool at its pin, its selfchecks, the mixed-scene check and the drawn-pixel check")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        triangles = {s: v["triangles"] for s, v in ctx.out["sizes"].items()}
        frames_per = CFG["frames_per_sample"]
        if ctx.mode != "full":
            plan = _plan("quick", triangles, frames_per, 0.0)
            (ctx.stage_dir / "estimate.json").write_text(json.dumps({"plan_runs": len(plan["runs"]), "note":
                "quick run: the full-run estimate is written at the quick run's summary"}, indent=1), encoding="utf-8")
            print("ESTIMATE_MIN n/a (quick run: wiring and control only; the full-run estimate is written at its summary)")
            return {"plan": plan, "estimate": _rel(ctx, ctx.stage_dir / "estimate.json"), "estimate_minutes": None}
        if not QUICK_RATES.is_file():
            raise fc.StepFailed("no measured rate: run the quick run first (its summary writes quick_rates.json)")
        stored = json.loads(QUICK_RATES.read_text(encoding="utf-8"))
        if stored.get("tool_sha256") != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{QUICK_RATES.name} was made by another tool; run the quick run again")
        rates = _rates_by_size({k: float(v) for k, v in stored["frame_ns"].items()}, triangles)
        plan = _plan("full", triangles, frames_per, float(stored["fixed_s_per_run"]))
        est = F.estimate_minutes(plan, rates)
        notes: List[str] = []
        print(f"  full-run estimate before shrinking: {est['minutes']:.1f} minutes over {len(plan['runs'])} runs")
        if est["minutes"] > TARGET_MIN:
            plan, notes = F.shrink(plan, rates, TARGET_MIN)
            est = F.estimate_minutes(plan, rates)
            for n in notes:
                print("  shrink: " + n)
        payload = {"minutes": round(est["minutes"], 1), "per_size_minutes": {k: round(v, 1) for k, v in est["per_size"].items()},
                   "runs": len(plan["runs"]), "rounds": plan["rounds"], "limit_minutes": LIMIT_MIN,
                   "target_minutes": TARGET_MIN, "shrink_notes": notes,
                   "fixed_s_per_run": stored["fixed_s_per_run"], "quick_rates_frame_ns": stored["frame_ns"],
                   "basis": "the quick run's measured rates at S10, scaled by each size's triangle total; the fixed cost per "
                            "run measured in the quick run (process, scene load, stats pass)"}
        (ctx.stage_dir / "estimate.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
        print(f"ESTIMATE_MIN {est['minutes']:.1f}")
        status = F.limit_status(est["minutes"], TARGET_MIN, LIMIT_MIN)
        if status == "refuse":
            raise Incomplete(f"estimate {est['minutes']:.0f} minutes is over the {LIMIT_MIN:.0f} minute limit even after the "
                             "shrink order; the run waits for the owner")
        if status == "warn":
            print(f"  WARNING: estimate {est['minutes']:.1f} is over the {TARGET_MIN:.0f} minute target")
        return {"plan": plan, "estimate": _rel(ctx, ctx.stage_dir / "estimate.json"),
                "estimate_minutes": est["minutes"], "shrink_notes": notes}
    return Stage("estimate", guarded(fn), "the plan of every run and the full-run minutes from the quick run's measured rates")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        plan = ctx.out["plan"]
        src = ctx.out
        guard = GuardReport()
        outputs: Dict[str, Dict[str, Any]] = {}
        log_dir = ctx.stage_dir / "logs"
        run_dir = ctx.stage_dir / "runs"
        log_dir.mkdir(parents=True, exist_ok=True)
        run_dir.mkdir(parents=True, exist_ok=True)
        for size, name, path, seed in plan["runs"]:
            frames = int(plan["sizes"][size]["frames"])
            repeats = int(plan["rounds"]) - int(plan["warmup"])
            key = _run_key(size, name, path, seed)
            out = run_dir / f"{key}.csv"
            stats = run_dir / f"{key}.stats.csv"
            scene = ctx.root / src["scene_files"][size]["scene"]
            ptxt = ctx.root / src["scene_files"][size]["paths"][path]
            mesh_table = ctx.root / src["meshes"][str(seed)]
            t0 = time.time()
            fc.run([TOOL, "--mode", "scene", "--scene", scene, "--path", ptxt, "--meshes", mesh_table,
                    "--arms", ",".join(plan["arms"]), "--frames", str(frames), "--warmup", str(plan["warmup"]),
                    "--repeats", str(repeats), "--order-seed", str(seed), "--zone-deg", str(CFG["zone_deg_v2"]),
                    "--slots", str(CFG["slots_v3"]), "--out", out, "--stats-out", stats],
                   cwd=fc.REPO, log=log_dir / f"{key}.log")
            wall = time.time() - t0
            log_text = (log_dir / f"{key}.log").read_text(encoding="utf-8")
            try:
                ms = F.parse_scene_ms(log_text)
            except ValueError as exc:
                raise fc.StepFailed(f"{key}: {exc}") from exc
            run = _read_run(out)
            stats_rows = _read_stats(stats)
            exp = src["sizes"][size]
            guard.collect(key, "renderer", run["meta"].get("renderer", ""), RENDERER,
                          RENDERER in run["meta"].get("renderer", ""), "the RTX 3080 renders this run")
            guard.collect(key, "scene loaded", f"{run['meta'].get('objects')} objects, {run['meta'].get('triangles')} triangles",
                          f"{exp['objects']} objects, {exp['triangles']} triangles",
                          int(run["meta"].get("objects", -1)) == exp["objects"]
                          and int(run["meta"].get("triangles", -1)) == exp["triangles"],
                          "every object and triangle of the layout")
            timed_ok = all(sum(1 for r in run["rows"] if r["arm"] == a and r["phase"] == "timed") == repeats for a in plan["arms"])
            guard.collect(key, "timed rows", "all arms", f"{repeats} per arm", timed_ok, "every arm has its timed rounds")
            guard.collect(key, "stats rows", ",".join(sorted(stats_rows)), ",".join(sorted(plan["arms"])),
                          set(stats_rows) == set(plan["arms"]), "the stats pass has every arm")
            outputs[key] = {"csv": _rel(ctx, out), "stats": _rel(ctx, stats), "log": _rel(ctx, log_dir / f"{key}.log"),
                            "size": size, "set": name, "path": path, "seed": seed, "scene_ms": ms, "wall_s": round(wall, 3)}
        guard.finish(ctx.stage_dir, fc.StepFailed, prefix="ERROR: ")
        return {"runs": outputs, "guard_report": _rel(ctx, ctx.stage_dir / "guard_report.json")}
    return Stage("timing", guarded(fn), "per run: the tool's scene mode (six arms, shuffled rounds, GPU timer queries)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        plan = ctx.out["plan"]
        runs = ctx.out["runs"]
        B, BS = int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"])
        repeats = int(plan["rounds"]) - int(plan["warmup"])
        per: Dict[str, Dict[str, Dict[str, float]]] = {}
        stats: Dict[str, Dict[str, Dict[str, float]]] = {}
        missing: List[str] = []
        for key, info in runs.items():
            rows = _read_run(ctx.root / info["csv"])["rows"]
            per[key] = {}
            for arm in plan["arms"]:
                timed = [r for r in rows if r["arm"] == arm and r["phase"] == "timed"]
                if len(timed) != repeats:
                    missing.append(f"{key} {arm} has {len(timed)} timed rows, expected {repeats}")
                    continue
                fr = [float(r["frame_ns"]) for r in timed]
                per[key][arm] = {
                    "frame_ns": F.median(fr), "p50_ns": F.percentile(fr, 50), "p95_ns": F.percentile(fr, 95),
                    "p99_ns": F.percentile(fr, 99), "gpu_ns": F.median([float(r["gpu_ns_per_frame"]) for r in timed]),
                    "submit_ns": F.median([float(r["submit_ns_per_frame"]) for r in timed]),
                    "decide_ns": F.median([float(r["decide_ns_per_frame"]) for r in timed]),
                    "kept": sum(float(r["frustum_kept_per_frame"]) for r in timed) / len(timed)}
            stats[key] = _read_stats(ctx.root / info["stats"])
        # The per-arm cells of the gate: the walk-through mix (the gate's set), ratios per seed over its paths.
        walk = CFG["walk_set"]
        cells: Dict[str, Dict[str, Dict[str, Any]]] = {a: {} for a in CACHE_ARMS}
        conditional_pool: Dict[Tuple[str, str, str], Dict[str, List[float]]] = {}
        ratio_rows: List[Dict[str, Any]] = []
        for s in plan["sizes"]:
            for arm in CACHE_ARMS:
                for base in (BASE_DRAW, BASE_FRUSTUM):
                    per_seed: Dict[int, List[float]] = {}
                    for name, plist in _sets(ctx.mode).items():
                        pooled = conditional_pool.setdefault((s, name, arm), {BASE_DRAW: [], BASE_FRUSTUM: []})
                        for path in plist:
                            for seed in _seeds(ctx.mode):
                                key = _run_key(s, name, path, seed)
                                if key not in per or arm not in per[key] or base not in per[key]:
                                    continue
                                ratio = per[key][arm]["frame_ns"] / per[key][base]["frame_ns"]
                                pooled[base].append(ratio)
                                if name == walk:
                                    per_seed.setdefault(seed, []).append(ratio)
                                ratio_rows.append({"size": s, "set": name, "path": path, "seed": seed, "arm": arm,
                                                   "base": base, "ratio": ratio})
                    if per_seed:
                        cells[arm].setdefault(s, {})[base] = F.seed_cells(
                            per_seed, B, BS, f"gate|{s}|{arm}|{base}")
        rows = [F.arm_row(arm, cells[arm]) for arm in CACHE_ARMS if cells[arm]]
        # The A/A control per size: the twin against its base over every path and seed of the run.
        aa_pairs: Dict[str, List[float]] = {s: [] for s in plan["sizes"]}
        for key, info in runs.items():
            if CFG["aa_arm"] in per[key] and CFG["aa_base"] in per[key]:
                aa_pairs[info["size"]].append(per[key][CFG["aa_arm"]]["frame_ns"] / per[key][CFG["aa_base"]]["frame_ns"])
        aa = F.aa_check({s: v for s, v in aa_pairs.items() if v}, B, BS, float(CFG["aa_ratio_max"]),
                        float(CFG["aa_half_width_max"]))
        for s in plan["sizes"]:
            for name, plist in _sets(ctx.mode).items():
                for path in plist:
                    for seed in _seeds(ctx.mode):
                        key = _run_key(s, name, path, seed)
                        for arm in ARMS:
                            if arm in CACHE_ARMS or key not in per or arm not in per[key]:
                                continue
                            for base in (BASE_DRAW, BASE_FRUSTUM):
                                if base == arm or base not in per[key]:
                                    continue
                                ratio_rows.append({"size": s, "set": name, "path": path, "seed": seed, "arm": arm,
                                                   "base": base, "ratio": per[key][arm]["frame_ns"] / per[key][base]["frame_ns"]})
        # Conditional results: per size, path set and arm, the medians over paths and seeds (decide nothing).
        cond = F.conditional_rows(conditional_pool)
        speed = ctx.out["path_speed_deg"]
        for c in cond:
            paths = _sets(ctx.mode)[c["set"]]
            c["camera_turn_deg_per_frame"] = round(F.median([speed[c["size"]][p] for p in paths]), 3)
        # Stats per (size, set, arm): the means over runs, and holes against the tool's exact reference (reported only).
        table: List[Dict[str, Any]] = []
        for s in plan["sizes"]:
            for name, plist in _sets(ctx.mode).items():
                for arm in ARMS:
                    vals = [stats[_run_key(s, name, p, sd)][arm] for p in plist for sd in _seeds(ctx.mode)
                            if _run_key(s, name, p, sd) in stats and arm in stats[_run_key(s, name, p, sd)]]
                    if not vals:
                        continue
                    t = {"size": s, "set": name, "arm": arm, "runs": len(vals)}
                    t["frustum_kept"] = F.median([v["frustum_kept_per_frame"] for v in vals])
                    t["objects_drawn"] = F.median([v["objects_drawn_per_frame"] for v in vals])
                    t["triangles"] = F.median([v["triangles_per_frame"] for v in vals])
                    t["parts"] = F.median([v["parts_per_frame"] for v in vals]) if arm in CACHE_ARMS else None
                    t["network_runs"] = F.median([v["network_runs_per_frame"] for v in vals]) if arm in CACHE_ARMS else None
                    t["hit_rate"] = F.median([v["hit_rate"] for v in vals]) if arm in CACHE_ARMS else None
                    ref = sum(v["reference_parts_per_frame"] for v in vals) if arm in CACHE_ARMS else 0.0
                    hid = sum(v["wrongly_hidden_parts_per_frame"] for v in vals) if arm in CACHE_ARMS else 0.0
                    t["holes_share"] = (hid / ref) if arm in CACHE_ARMS and ref > 0 else None
                    fr = [per[_run_key(s, name, p, sd)][arm]["frame_ns"] for p in plist for sd in _seeds(ctx.mode)
                          if _run_key(s, name, p, sd) in per and arm in per[_run_key(s, name, p, sd)]]
                    t["frame_ns"] = F.median(fr) if fr else None
                    table.append(t)
        scores = {"rows": rows, "cells": cells, "aa": aa, "conditional": cond, "ratios": ratio_rows, "table": table,
                  "missing": missing, "bootstrap": {"resamples": B, "seed": BS}, "runs_scored": len(runs),
                  "per_run": per, "pct_note": "p50/p95/p99 are over the timed rounds of a run (per frame, not per decision)"}
        (ctx.stage_dir / "scores.json").write_text(json.dumps(scores, indent=1, sort_keys=True), encoding="utf-8")
        print(f"  runs scored {len(runs)}, gate rows {len(rows)}, A/A sizes {len(aa)}, missing rows {len(missing)}")
        return {"scores": _rel(ctx, ctx.stage_dir / "scores.json")}
    return Stage("score", guarded(fn), "per-arm gate cells, the A/A control, conditional medians, stats and holes")


def _gate_text_table(rows: List[Dict[str, Any]]) -> List[str]:
    lines = ["| arm | median vs draw_all (worst size) | upper vs draw_all | median vs obj_frustum (worst size) | "
             "upper vs obj_frustum | per-arm verdict |", "|---|---:|---:|---:|---:|---|"]
    for r in rows:
        ok = all(c.holds(r) for c in GATE_SPEC.criteria)
        lines.append(f"| {r['unit']} | {r['med_draw_all']:.4f} | {r['hi_draw_all']:.4f} | {r['med_obj_frustum']:.4f} | "
                     f"{r['hi_obj_frustum']:.4f} | {'PASS' if ok else 'FAIL'} |")
    return lines


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
        plan = ctx.out["plan"]
        full = ctx.mode == "full"
        aa = scores["aa"]
        sizes = list(plan["sizes"])
        rows = scores["rows"]
        result = None
        if full:
            status = F.aa_status(aa, sizes)
            if status is not None:
                raise Incomplete(f"the A/A control is outside its limits, so the timing is not usable: {status}")
            if scores["missing"]:
                raise Incomplete(f"rows missing: {len(scores['missing'])} (first: {scores['missing'][0]})")
            result = GATE_SPEC.evaluate(rows, expected=len(CACHE_ARMS))
        lines = _summary_lines(ctx, scores, rows, aa, full)
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:16]))
        if ctx.mode != "full":
            # The quick run: measured rates and the fixed cost per run, for the full run's estimate (never a result).
            frame_ns: Dict[str, float] = {}
            for arm in ARMS:
                vals = [scores["per_run"][k][arm]["frame_ns"] for k in scores["per_run"] if arm in scores["per_run"][k]]
                if vals:
                    frame_ns[arm] = F.median(vals)
            fixed = [float(v["wall_s"]) - float(v["scene_ms"]["rounds_ms"]) / 1000.0
                     for v in ctx.out["runs"].values()]
            fixed_s = F.median(fixed)
            QUICK_RATES.parent.mkdir(parents=True, exist_ok=True)
            QUICK_RATES.write_text(json.dumps({"frame_ns": frame_ns, "fixed_s_per_run": fixed_s,
                                               "tool_sha256": CFG["tool_sha256"], "source": ctx.root.as_posix(),
                                               "sizes": ctx.p["sizes"], "note": "measured in the quick run at S10"},
                                              indent=1), encoding="utf-8")
            # The quick run builds S10 only; the other sizes use idea 166's layout counts (config projection_triangles,
            # checked against the layout files by tests/test_pins_and_layout.py).
            triangles = {k: int(v) for k, v in CFG["projection_triangles"].items()}
            triangles.update({s: v["triangles"] for s, v in ctx.out["sizes"].items()})
            full_plan = _plan("full", triangles, CFG["frames_per_sample"], fixed_s)
            est = F.estimate_minutes(full_plan, _rates_by_size(frame_ns, triangles))
            proj = {"tool_sha256": CFG["tool_sha256"], "minutes_unshrunk": round(est["minutes"], 1),
                    "per_size_minutes": {k: round(v, 1) for k, v in est["per_size"].items()},
                    "runs": len(full_plan["runs"]), "rounds": full_plan["rounds"], "fixed_s_per_run": round(fixed_s, 3),
                    "from": "this quick run's rates at S10 and its measured fixed cost per run, scaled by triangles (rough)"}
            (ctx.stage_dir / "estimate_projection.json").write_text(json.dumps(proj, indent=1), encoding="utf-8")
            print(f"  full-run projection from this quick run: {proj['minutes_unshrunk']} minutes over {proj['runs']} runs "
                  f"(before the shrink order)")
            raise Incomplete("quick run: wiring, the A/A control and the measured rates only; a quick run is never a result")
        # Reported arms: every other arm timed on the gate's walk-through mix, as a ratio against the GATED arm: the
        # fastest cache arm that passes the declared gate (v3 when none passes). Ratios come from the run's own frame
        # times (scores.json); the A/A twin is not a method; a cache arm names its idea's graduated folder as its winner.
        passes = lambda r: all(c.holds(r) for c in GATE_SPEC.criteria)  # noqa: E731
        gated = F.pick_gated(rows, passes, CFG["gated_default"]) if rows else CFG["gated_default"]
        walk = CFG["walk_set"]
        size_of = {k: v["size"] for k, v in ctx.out["runs"].items()}
        set_of = {k: v["set"] for k, v in ctx.out["runs"].items()}
        walk_keys = [k for k in scores["per_run"] if set_of.get(k) == walk]
        arms_out = F.reported_arm_list(scores["per_run"], walk_keys, ARMS, gated, sizes, size_of, CACHE_ARMS,
                                       CFG["sibling_winners"], CFG["aa_arm"])
        RA.write_reported_arms(ctx.root, gated=gated, arms=arms_out, written_by="flow",
                               evidence=f"full run: every arm timed on the gate's walk-through mix, ratio against {gated}")
        # Breakdown of the gated baseline at the largest size, walk-through mix: draw (GPU or submit) and traversal (decide).
        big = sizes[-1]
        tb = [scores["per_run"][k][BASE_FRUSTUM] for k in scores["per_run"] if k.startswith(f"{big}_{CFG['walk_set']}_")
              and BASE_FRUSTUM in scores["per_run"][k]]
        draw_us = F.median([max(t["gpu_ns"], t["submit_ns"]) for t in tb]) / 1000.0
        dec_us = F.median([t["decide_ns"] for t in tb]) / 1000.0
        shares = {name: len(paths) / sum(len(p) for p in _sets("full").values()) for name, paths in _sets("full").items()}
        BD.write_breakdown(ctx.root, {"draw": draw_us, "traversal": dec_us}, None, shares,
                           notes=f"{BASE_FRUSTUM} at {big}, walk-through mix: draw = max(GPU, submit) per frame, traversal = "
                                 "the host's per-object frustum test; medians over runs; path shares by path count",
                           unit="per_frame")
        if result is not None:
            ctx.metrics["aa_abs_error_max"] = round(max(a["aa_abs_error"] for a in aa.values()), 6)
            ctx.metrics["aa_halfwidth_max"] = round(max(a["aa_halfwidth"] for a in aa.values()), 6)
            for r in rows:
                ctx.metrics[f"{r['unit']}_med_draw_all"] = round(r["med_draw_all"], 5)
                ctx.metrics[f"{r['unit']}_med_obj_frustum"] = round(r["med_obj_frustum"], 5)
            return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
        raise Incomplete("no gate result")
    return Stage("summary", guarded(fn), "gate_summary.md, reported_arms.json, breakdown.json and the GateSpec decision")


def _median_ratio(ratios: List[Dict[str, Any]], size: str, arm: str, base: str) -> Optional[float]:
    vals = [r["ratio"] for r in ratios if r["size"] == size and r["arm"] == arm and r["base"] == base]
    return F.median(vals) if vals else None


def _summary_lines(ctx: Context, scores: Dict[str, Any], rows: List[Dict[str, Any]], aa: Dict[str, Any], full: bool) -> List[str]:
    mode = "FULL RUN" if full else "QUICK RUN (wiring and control only; never a result)"
    lines = [f"# Idea 171: scene visibility caches (fixed), summary ({mode})", "",
             "Plain English; percentages are of the frame. Frame time = max(GPU, submit) + decide, per frame (every cost "
             "inside). Holes (wrongly hidden parts) are reported only.", ""]
    lines += ["## Declared gate: one verdict per cache arm", ""]
    if rows:
        lines += _gate_text_table(rows)
    else:
        lines += ["- no gate rows"]
    lines += ["", "## A/A control (obj_frustum_b against obj_frustum, per size)", "",
              "| size | ratio | error from 1 | half-width | pairs | within limits |", "|---|---:|---:|---:|---:|---|"]
    for s, a in aa.items():
        lines.append(f"| {s} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | {a['pairs']} | "
                     f"{'yes' if a['ok'] else 'NO'} |")
    pix = ctx.out.get("pixel_check", {})
    lines += ["", "## Wrongly hidden parts and pixels (reported only, never a criterion)", "",
              f"Drawn-pixel check of the tool: the arm's own indirect draw of each frustum-kept object against the exact "
              f"per-object reference, S10, path {ctx.out.get('pixel_check_path', '-')}, seed {ctx.out.get('pixel_check_seed', '-')}, "
              f"{CFG['check_frames']} frames from empty caches.", "",
              "| arm | hidden parts (share of visible parts) | hidden pixels (share of visible pixels) |", "|---|---:|---:|"]
    for arm in CACHE_ARMS:
        if arm in pix:
            lines.append(f"| {arm} | {pix[arm]['hidden_parts_pct']:.3f} % | {pix[arm]['hidden_pixels_pct']:.3f} % |")
        else:
            lines.append(f"| {arm} | - | - |")
    mixed = ctx.out.get("mixed_check", {})
    if mixed:
        lines += ["", f"Mixed-scene check: {mixed.get('differing')} differing object-frames of {mixed.get('object_frames')} "
                      f"(the same object in the scene and alone, each cache arm)."]
    lines += ["", "## Tables per path set and scene size, every arm", ""]
    for name in _sets(ctx.mode):
        lines += [f"### {name} (paths: {', '.join(_sets(ctx.mode)[name])})", "",
                  "| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn "
                  "| parts drawn | network runs | hit rate | holes (share of visible parts) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for t in scores["table"]:
            if t["set"] != name:
                continue
            vd = _cell_ratio(scores["ratios"], t["size"], name, t["arm"], BASE_DRAW)
            vf = _cell_ratio(scores["ratios"], t["size"], name, t["arm"], BASE_FRUSTUM)
            fus = "" if t["frame_ns"] is None else f"{t['frame_ns'] / 1000:.1f}"
            lines.append(f"| {t['size']} | {t['arm']} | {fus} | {_fmt(vd)} | {_fmt(vf)} | {t['frustum_kept']:.2f} | "
                         f"{t['objects_drawn']:.2f} | {t['triangles']:.0f} | {_fmt(t['parts'], 0)} | "
                         f"{_fmt(t['network_runs'], 2)} | {_pct(t['hit_rate'])} | {_pct(t['holes_share'], 3)} |")
        lines.append("")
    lines += ["## Conditional results (decide nothing; each claim carries its condition)", ""]
    lines += ["| size | path set (camera turn) | arm | vs draw_all | vs obj_frustum | beats both baselines |",
              "|---|---|---|---:|---:|---|"]
    for c in scores["conditional"]:
        lines.append(f"| {c['size']} | {c['set']} ({c['camera_turn_deg_per_frame']} deg per frame) | {c['arm']} | "
                     f"{c['median_vs_draw_all']:.4f} | {c['median_vs_obj_frustum']:.4f} | "
                     f"{'yes' if c['beats_both'] else 'no'} |")
    lines += [""]
    for item in F.conditional_summary(scores["conditional"], CACHE_ARMS):
        lines.append(f"- {item['arm']}: {item['text']}.")
    lines += [""]
    lines += ["", "## Time per frame, percentiles over the timed rounds (per frame, not per decision)", "",
              "| size | arm | p50 us | p95 us | p99 us | decide p50 us |", "|---|---|---:|---:|---:|---:|"]
    walk = CFG["walk_set"]
    for s in sorted({k.split("_")[0] for k in scores["per_run"]}):
        for arm in ARMS:
            pr = [scores["per_run"][k][arm] for k in scores["per_run"] if k.startswith(f"{s}_{walk}_") and arm in scores["per_run"][k]]
            if pr:
                lines.append(f"| {s} | {arm} | {F.median([p['p50_ns'] for p in pr]) / 1000:.1f} | "
                             f"{F.median([p['p95_ns'] for p in pr]) / 1000:.1f} | {F.median([p['p99_ns'] for p in pr]) / 1000:.1f} | "
                             f"{F.median([p['decide_ns'] for p in pr]) / 1000:.2f} |")
    lines += ["", "## Rows missing", ""] + [f"- {m}" for m in scores["missing"]] + ([] if scores["missing"] else ["- none"])
    lines += ["", "## Notes", "",
              "- The stats columns come from one untimed pass over the first frames of each path from empty caches.",
              "- 'Objects drawn' is the number of objects with at least one part drawn (read back); 'frustum kept' is the "
              "per-object frustum count. They are not the same column (owner item 168).",
              "- Holes are measured against the tool's exact per-object reference (same object-frame camera); reported only.",
              "- Triangles drawn of a cache arm are read back from its indirect commands (index count / 3).", ""]
    return lines


def _cell_ratio(ratios: List[Dict[str, Any]], size: str, name: str, arm: str, base: str) -> Optional[float]:
    vals = [r["ratio"] for r in ratios if r["size"] == size and r["set"] == name and r["arm"] == arm and r["base"] == base]
    return F.median(vals) if vals else None


def _fmt(v: Optional[float], nd: int = 4) -> str:
    return "-" if v is None else f"{v:.{nd}f}"


def _pct(v: Optional[float], nd: int = 1) -> str:
    return "-" if v is None else f"{100.0 * v:.{nd}f} %"


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(sizes=SIZES, sets=CFG["sets"], seeds=CFG["seeds"]),
    quick=dict(sizes=CFG["quick"]["sizes"], sets=CFG["quick"]["sets"], seeds=CFG["quick"]["seeds"]),
)

STAGES = [source_stage(), tool_stage(), estimate_stage(), timing_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=CFG["gate"], params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()
