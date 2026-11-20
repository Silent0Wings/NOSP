"""
Idea 174 (build of the GPU bin test): winner 168's scene test with one new arm, t147_gpu.

Each object of idea 166's scene decides which groups to draw from a stored table of its own mesh (one table per mesh and seed,
exported from idea 132's recorded answers). Arms:
    t145      winner 145's stored table alone (winner 168's arm, a sibling winner; reported)
    t147      the same table with winner 147's normal bins, the bin test on the host per kept object (reported; a recorded fail)
    t147_gpu  the same table, the bin test of every kept object in ONE GPU compute pass per frame, one record upload, one
              barrier and one indirect multi-draw per kept object, all inside the clock (THE GATED ARM)
    t147_oracle  the upper limit of the parent measurement: the bin ranges computed before the clock (NOT a method)
Baselines: draw everything, and the per-object frustum test (the strongest). Holes (wrongly hidden groups and pixels) are
reported only. No network anywhere in this idea.

GATE (owner_decisions items 159 (o), 184 (1), 186, 196): every scene size passes when t147_gpu's whole frame time is below
obj_frustum AND below draw_all on the walk-through mix (median below 1, 95 % upper end below 1, worst of seeds 1337, 2024, 7).
One verdict unit per scene size (10, 40, 160 objects); PASS needs all three.

Stages (the pipeline engine of playground/_shared):

    source     the pins; the scene and path text files (S10, S40, S160); the table of every mesh per seed (27 tables,
               written by scripts/table_export.py into the stage folder); the camera speed of each path
    tool       the native tool at its pin; selfcheck, scene selfcheck, the 27 table checks against idea 145 and numpy,
               the mixed-scene check (every table arm's draws against each object's own mesh, t147_gpu included; differing
               must be 0), the GPU bin check (differing_bins and differing_pixels must be 0), the oracle check, the renderer
    estimate   the plan of every run; the full-run minutes from the quick run's measured rates; the shrink order over
               the target; ESTIMATE_MIN printed as one line; over the limit (180 minutes) the run is refused
    timing     per run (size, path set, path, seed): the tool's scene mode, every arm in shuffled rounds
    score      ratios per run; the gate's cells per scene size (95 % bootstrap over paths, worst seed); the worth-it cells;
               the A/A control; the conditional cells; the stats per run; the drawn-pixel check per size (untimed)
    summary    gate_summary.md; reported_arms.json; breakdown.json; the GateSpec decision (full)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
  python scripts/run_flow.py --help

A quick run (S10, the walk-through and slow sets, seed 1337, 20 rounds with 5 warm-up) checks the wiring, the A/A control
and the measured rates for the estimate; it is never a result and ends INCOMPLETE. A full run needs the quick run first.
Plan: .ignore/implementation/plan_scene_table_gpu_bins_pass.md. Tool: playground/174_scene_table_gpu_bins_pass/cpp.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# The GPU tool needs the discrete GPU (the flow checks the renderer is the RTX 3080).
os.environ.setdefault("NvOptimusEnablement", "1")
os.environ.setdefault("AmdPowerXpressRequestHighPerformance", "1")

import flow_common as fc  # type: ignore # noqa: E402
import flow_math as F  # noqa: E402
import scene_layout as L  # noqa: E402
import scene_text as T  # noqa: E402
import table_export as TE  # noqa: E402
import reported_arms as RA  # type: ignore # noqa: E402
import breakdown as BD  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from guard_report import GuardReport  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG_NAME = "scene_stored_tables.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
SCENE_DIR = fc.REPO / CFG["scene_dir"]
ARMS: List[str] = list(CFG["arms"])
TABLE_ARMS: List[str] = list(CFG["table_arms"])
BASE_DRAW, BASE_FRUSTUM = "draw_all", "obj_frustum"
GATED = CFG["gated_arm"]  # t147_gpu: the one-pass GPU bin test (the arm the gate judges)
REFERENCE = CFG["reference_arm"]  # t145: the stored table alone (winner 168's arm)
HOST_ARM = CFG["host_bins_arm"]  # t147: the bins on the host (a recorded fail in winner 168's scene test)
ORACLE_ARM = CFG["oracle_arm"]  # t147_oracle: an upper limit, not a method (it knows the camera path in advance)
SIZES: List[str] = list(CFG["sizes"])
RENDERER = CFG["renderer_required"]
QUICK_RATES = fc.REPO / "playground" / "_output" / IDEA.name / "quick" / "quick_rates.json"
LIMIT_MIN = float(CFG["estimate_limit_minutes"])
TARGET_MIN = float(CFG["estimate_target_minutes"])
# The gate: one verdict unit per scene size; the gated arm is below both baselines (median and 95 % upper end, worst seed).
GATE_SPEC = GateSpec(
    quantifier="every", unit="scene size",
    criteria=(Criterion("med_draw_all", "<", 1.0), Criterion("hi_draw_all", "<", 1.0),
              Criterion("med_obj_frustum", "<", 1.0), Criterion("hi_obj_frustum", "<", 1.0)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SIZES), model_scored=False,
    baseline="draw_all and obj_frustum (the strongest per-object baseline), on the same device path, every cost inside",
    min_views_full=108, min_seeds_full=3,
    notes="the standard gate (owner_decisions items 159 (o), 184 (1), 186, 196): below the strongest baseline and below "
          "draw-everything at every scene size, worst of 3 seeds, the upper end below 1; holes reported only.")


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


def _plan(mode: str, triangles: Dict[str, int], fixed_s: float) -> Dict[str, Any]:
    """Every run of this mode: size, path set, path, seed. The arms, the rounds (warm-up + timed), the fixed cost per run."""
    sizes = _sizes(mode)
    runs = [[s, name, path, seed] for s in sizes for name, paths in _sets(mode).items() for path in paths
            for seed in _seeds(mode)]
    frames_per = CFG["frames_per_sample"]
    return {"sizes": {s: {"frames": int(frames_per[s]), "triangles": int(triangles[s])} for s in sizes},
            "runs": runs, "arms": ARMS, "rounds": int(CFG["rounds_total"]), "warmup": int(CFG["warmup"]),
            "fixed_s": float(fixed_s)}


def _rates_by_size(rates_s10: Dict[str, float], triangles: Dict[str, int]) -> Dict[str, Dict[str, float]]:
    """Each arm's quick frame time at S10 scaled by each size's triangle total (a projection; the full run measures)."""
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


def _lines_with(text: str, prefix: str) -> List[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip().startswith(prefix)]


def _kv(line: str) -> Dict[str, str]:
    """The key=value fields of a tool line (the first token is the line's tag)."""
    out: Dict[str, str] = {}
    for tok in line.split()[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def _renderer_ok(text: str) -> bool:
    return RENDERER in text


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
        # One table per mesh and seed (idea 132's answers, the 288-key table), and one mesh table per seed.
        man = json.loads((SCENE_DIR / "scene_manifest.json").read_text(encoding="utf-8"))
        lay0 = L.read_layout(SCENE_DIR / f"{ctx.p['sizes'][0]}.json")
        tables: Dict[str, str] = {}
        table_files: Dict[str, Dict[str, str]] = {}
        for seed in _seeds(ctx.mode):
            lines = [f"# idea 174 mesh table, seed {seed}: index path max_group rig_x rig_y rig_z unit table"]
            table_files[str(seed)] = {}
            for k, name in enumerate(CFG["meshes_pool"]):
                tbl, _csv = TE.export(name, seed, ctx.stage_dir / "tables")
                pool = man["pool"][name]
                rig = " ".join(f"{float(v):.9g}" for v in pool["rig_centre"])
                table_files[str(seed)][name] = _rel(ctx, tbl)
                lines.append(f"{k} {lay0['pool'][name]['path']} {int(CFG['max_group'])} {rig} "
                             f"{float(pool['unit_radius']):.9g} {Path(tbl).resolve().as_posix()}")
            p = ctx.stage_dir / f"meshes_seed{seed}.txt"
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            tables[str(seed)] = _rel(ctx, p)
        print("  scene sizes: " + ", ".join(f"{s} {v['objects']} objects {v['triangles']} triangles"
                                           for s, v in sizes.items()))
        return {"sizes": sizes, "scene_files": scene_files, "path_speed_deg": speed, "meshes": tables,
                "table_files": table_files, "pins_checked": len(CFG["pins"])}
    return Stage("source", guarded(fn), "the pins; the scene sizes; the scene, path and mesh table files; the 27 tables")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        fc.run([TOOL, "--mode", "selfcheck"], cwd=fc.REPO, log=ctx.stage_dir / "self_check.log")
        fc.run([TOOL, "--mode", "scene_selfcheck"], cwd=fc.REPO, log=ctx.stage_dir / "scene_self_check.log")
        for name in ("self_check.log", "scene_self_check.log"):
            if not _renderer_ok((ctx.stage_dir / name).read_text(encoding="utf-8")):
                raise fc.StepFailed(f"{name}: the renderer is not the {RENDERER}")
        # The 27 tables against idea 145's stored rows and numpy's keys (0 differing required).
        table_checks = []
        for seed in _seeds(ctx.mode):
            for name in CFG["meshes_pool"]:
                res = TE.check(name, seed, ctx.stage_dir / "table_checks")
                table_checks.append(res)
                if res["keys_differing_numpy"] or res["rows_differing_idea145"] or res["part_lists_differing_idea145"]:
                    raise fc.StepFailed(f"table {name} seed {seed} differs: {json.dumps(res)}")
        (ctx.stage_dir / "table_checks.json").write_text(json.dumps(table_checks, indent=1), encoding="utf-8")
        c = CFG["check"]
        src = ctx.out
        scene = ctx.root / src["scene_files"][c["size"]]["scene"]
        ptxt = ctx.root / src["scene_files"][c["size"]]["paths"][c["path"]]
        mesh_table = ctx.root / src["meshes"][str(c["seed"])]
        # The mixed-scene check: every table arm's real draws of every kept object, against its own mesh (0 differing).
        mixed_log = ctx.stage_dir / "mixed_check.log"
        proc = fc.run([TOOL, "--mode", "scene_mixed_selfcheck", "--scene", scene, "--path", ptxt, "--meshes", mesh_table,
                       "--frames", str(c["frames"])], cwd=fc.REPO, log=mixed_log)
        mixed = _lines_with(proc.stdout + proc.stderr, "MIXED_CHECK")
        if len(mixed) != 1:
            raise fc.StepFailed(f"expected one MIXED_CHECK line, found {len(mixed)}")
        differing = int(_kv(mixed[0])["differing"])
        if differing != 0:
            raise fc.StepFailed(f"ERROR: {mixed[0]}")
        # The GPU bin check: t147_gpu's entries against t147's bins frame by frame, and the pixels of both (0 and 0 required;
        # boundary bins, where a cone test lies within 1e-4 of its threshold, are reported by the tool and never an error).
        gpu_proc = fc.run([TOOL, "--mode", "gpu_bins_selfcheck", "--scene", scene, "--path", ptxt, "--meshes", mesh_table,
                           "--frames", str(c["gpu_frames"])], cwd=fc.REPO, log=ctx.stage_dir / "gpu_bins_check.log",
                          ok_codes=(0, 1))
        gpu_lines = _lines_with(gpu_proc.stdout + gpu_proc.stderr, "GPUBINS_CHECK")
        if len(gpu_lines) != 1:
            raise fc.StepFailed(f"expected one GPUBINS_CHECK line, found {len(gpu_lines)}")
        gv = _kv(gpu_lines[0])
        if int(gv["differing_bins"]) != 0 or int(gv["differing_pixels"]) != 0:
            raise fc.StepFailed(f"ERROR: {gpu_lines[0]}")
        # The oracle check: t147_oracle's ranges and pixels against t147 (0 and 0 required).
        oracle_proc = fc.run([TOOL, "--mode", "oracle_selfcheck", "--scene", scene, "--path", ptxt, "--meshes", mesh_table,
                              "--frames", str(c["oracle_frames"])], cwd=fc.REPO, log=ctx.stage_dir / "oracle_check.log")
        oracle_lines = _lines_with(oracle_proc.stdout + oracle_proc.stderr, "ORACLE_CHECK")
        if len(oracle_lines) != 1:
            raise fc.StepFailed(f"expected one ORACLE_CHECK line, found {len(oracle_lines)}")
        okv = _kv(oracle_lines[0])
        if int(okv["differing_ranges"]) != 0 or int(okv["differing_pixels"]) != 0:
            raise fc.StepFailed(f"ERROR: {oracle_lines[0]}")
        return {"tool": CFG["tool"], "tool_sha256": CFG["tool_sha256"],
                "self_check": _rel(ctx, ctx.stage_dir / "self_check.log"),
                "scene_self_check": _rel(ctx, ctx.stage_dir / "scene_self_check.log"),
                "table_checks": _rel(ctx, ctx.stage_dir / "table_checks.json"),
                "tables_checked": len(table_checks), "mixed_check": mixed[0], "gpu_bins_check": gpu_lines[0],
                "oracle_check": oracle_lines[0]}
    return Stage("tool", guarded(fn), "the native tool at its pin; selfchecks; the 27 tables; mixed, GPU bin and oracle checks")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        triangles = F.triangles_for(ctx.out["sizes"])
        if ctx.mode != "full":
            plan = _plan("quick", triangles, 0.0)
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
        plan = _plan("full", triangles, float(stored["fixed_s_per_run"]))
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
        try:
            F.check_estimate(est["minutes"], LIMIT_MIN)
        except ValueError as exc:
            raise Incomplete(f"{exc} even after the shrink order; the run is refused and waits for the owner") from exc
        if est["minutes"] > TARGET_MIN:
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
        repeats = int(plan["rounds"]) - int(plan["warmup"])
        for size, name, path, seed in plan["runs"]:
            frames = int(plan["sizes"][size]["frames"])
            key = _run_key(size, name, path, seed)
            out = run_dir / f"{key}.csv"
            stats = run_dir / f"{key}.stats.csv"
            scene = ctx.root / src["scene_files"][size]["scene"]
            ptxt = ctx.root / src["scene_files"][size]["paths"][path]
            mesh_table = ctx.root / src["meshes"][str(seed)]
            t0 = time.time()
            fc.run([TOOL, "--mode", "scene", "--scene", scene, "--path", ptxt, "--meshes", mesh_table,
                    "--arms", ",".join(plan["arms"]), "--frames", str(frames), "--warmup", str(plan["warmup"]),
                    "--repeats", str(repeats), "--order-seed", str(seed), "--out", out, "--stats-out", stats],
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
    return Stage("timing", guarded(fn), "per run: the tool's scene mode (every arm, shuffled rounds, GPU timer queries)")


def pixel_stage_rows(ctx: Context) -> Dict[str, Dict[str, Dict[str, float]]]:
    """The drawn-pixel check per size (untimed, on the check's path and seed): size -> arm -> the PIXEL_CHECK fields."""
    c = CFG["check"]
    src = ctx.out
    out: Dict[str, Dict[str, Dict[str, float]]] = {}
    for size in ctx.p["sizes"]:
        scene = ctx.root / src["scene_files"][size]["scene"]
        ptxt = ctx.root / src["scene_files"][size]["paths"][c["path"]]
        mesh_table = ctx.root / src["meshes"][str(c["seed"])]
        log = ctx.stage_dir / "pixels" / f"{size}_drawn_pixels.log"
        proc = fc.run([TOOL, "--mode", "drawn_pixels_selfcheck", "--scene", scene, "--path", ptxt, "--meshes", mesh_table,
                       "--frames", str(c["frames"])], cwd=fc.REPO, log=log)
        lines = _lines_with(proc.stdout + proc.stderr, "PIXEL_CHECK")
        if len(lines) != len(TABLE_ARMS):
            raise fc.StepFailed(f"{size}: expected {len(TABLE_ARMS)} PIXEL_CHECK lines, found {len(lines)}")
        out[size] = {}
        for ln in lines:
            kv = _kv(ln)
            out[size][kv["arm"]] = {k: float(v) for k, v in kv.items() if k != "arm"}
    return out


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
        walk = CFG["walk_set"]

        def cell(s: str, arm: str, base: str) -> Optional[Dict[str, Any]]:
            """The arm's ratio against the base per path and seed over the walk-through mix, worst seed (None if no run)."""
            per_seed: Dict[int, List[float]] = {}
            for path in _sets(ctx.mode)[walk]:
                for seed in _seeds(ctx.mode):
                    key = _run_key(s, walk, path, seed)
                    if key in per and arm in per[key] and base in per[key]:
                        per_seed.setdefault(seed, []).append(per[key][arm]["frame_ns"] / per[key][base]["frame_ns"])
            return F.seed_cells(per_seed, B, BS, f"cell|{s}|{arm}|{base}") if per_seed else None

        # The gate: one verdict unit per scene size (the gated arm against both baselines). Worth-it: against the table alone,
        # the host bins and the upper limit (reported). A size with a missing cell has no row: the gate then cannot pass.
        gate_rows: List[Dict[str, Any]] = []
        worth: Dict[str, Dict[str, Any]] = {}
        for s in plan["sizes"]:
            gate_cells = {base: cell(s, GATED, base) for base in (BASE_DRAW, BASE_FRUSTUM)}
            if all(v is not None for v in gate_cells.values()):
                gate_rows.append(F.size_gate_row(s, gate_cells))
            worth[s] = {"vs_reference": cell(s, GATED, REFERENCE), "vs_host": cell(s, GATED, HOST_ARM),
                        "vs_oracle": cell(s, GATED, ORACLE_ARM)}
        # Every ratio of every arm against both baselines, per run (for the per-set tables) and the conditional pool.
        conditional_pool: Dict[Tuple[str, str, str], Dict[str, List[float]]] = {}
        ratio_rows: List[Dict[str, Any]] = []
        for s in plan["sizes"]:
            for arm in TABLE_ARMS:
                for name, plist in _sets(ctx.mode).items():
                    pooled = conditional_pool.setdefault((s, name, arm), {BASE_DRAW: [], BASE_FRUSTUM: []})
                    for path in plist:
                        for seed in _seeds(ctx.mode):
                            key = _run_key(s, name, path, seed)
                            for base in (BASE_DRAW, BASE_FRUSTUM):
                                if key not in per or arm not in per[key] or base not in per[key]:
                                    continue
                                ratio = per[key][arm]["frame_ns"] / per[key][base]["frame_ns"]
                                pooled[base].append(ratio)
                                ratio_rows.append({"size": s, "set": name, "path": path, "seed": seed, "arm": arm,
                                                   "base": base, "ratio": ratio})
        # The A/A control: the twin against its base over every path and seed of the run, per size.
        aa_pairs: Dict[str, List[float]] = {s: [] for s in plan["sizes"]}
        for key, info in runs.items():
            if CFG["aa_arm"] in per[key] and CFG["aa_base"] in per[key]:
                aa_pairs[info["size"]].append(per[key][CFG["aa_arm"]]["frame_ns"] / per[key][CFG["aa_base"]]["frame_ns"])
        aa = F.aa_check({s: v for s, v in aa_pairs.items() if v}, B, BS, float(CFG["aa_ratio_max"]),
                        float(CFG["aa_half_width_max"]))
        cond = F.conditional_rows(conditional_pool)
        speed = ctx.out["path_speed_deg"]
        for c in cond:
            paths = _sets(ctx.mode)[c["set"]]
            c["camera_turn_deg_per_frame"] = round(F.median([speed[c["size"]][p] for p in paths]), 3)
        table: List[Dict[str, Any]] = []
        for s in plan["sizes"]:
            for name, plist in _sets(ctx.mode).items():
                for arm in ARMS:
                    keys = [_run_key(s, name, p, sd) for p in plist for sd in _seeds(ctx.mode)]
                    vals = [stats[k][arm] for k in keys if k in stats and arm in stats[k]]
                    if not vals:
                        continue
                    t = {"size": s, "set": name, "arm": arm, "runs": len(vals)}
                    t["frustum_kept"] = F.median([v["frustum_kept"] for v in vals])
                    t["objects_drawn"] = F.median([v["objects_drawn_per_frame"] for v in vals])
                    t["triangles"] = F.median([v["triangles_per_frame"] for v in vals])
                    t["parts"] = F.median([v["parts_per_frame"] for v in vals]) if arm in TABLE_ARMS else None
                    t["rows_beyond"] = F.median([v["rows_beyond_last_band_per_frame"] for v in vals]) if arm in TABLE_ARMS else None
                    ref = sum(v["reference_parts_per_frame"] for v in vals) if arm in TABLE_ARMS else 0.0
                    hid = sum(v["wrongly_hidden_parts_per_frame"] for v in vals) if arm in TABLE_ARMS else 0.0
                    t["holes_share"] = (hid / ref) if arm in TABLE_ARMS and ref > 0 else None
                    t["draw_calls"] = F.median([v["draw_calls_per_frame"] for v in vals])
                    t["indirect_commands"] = F.median([v["indirect_commands_per_frame"] for v in vals])
                    t["index_ranges"] = F.median([v["index_ranges_per_frame"] for v in vals])
                    t["commands_touched"] = F.median([v["commands_touched_per_frame"] for v in vals])
                    t["commands_drawn"] = F.median([v["commands_nonzero_per_frame"] for v in vals])
                    t["bin_tests"] = F.median([v["bin_tests_per_frame"] for v in vals]) if arm == HOST_ARM else None
                    t["bin_cone_tests"] = F.median([v["bin_cone_tests_per_frame"] for v in vals]) if arm == HOST_ARM else None
                    fr = [per[k][arm]["frame_ns"] for k in keys if k in per and arm in per[k]]
                    t["frame_ns"] = F.median(fr) if fr else None
                    table.append(t)
        # The drawn-pixel check per size (untimed): reported only.
        pixels = pixel_stage_rows(ctx)
        scores = {"gate_rows": gate_rows, "worth": worth, "aa": aa, "conditional": cond, "ratios": ratio_rows,
                  "table": table, "pixels": pixels, "missing": missing,
                  "bootstrap": {"resamples": B, "seed": BS}, "runs_scored": len(runs), "per_run": per,
                  "pct_note": "p50/p95/p99 are over the timed rounds of a run (per frame, not per decision)"}
        (ctx.stage_dir / "scores.json").write_text(json.dumps(scores, indent=1, sort_keys=True), encoding="utf-8")
        print(f"  runs scored {len(runs)}, gate units {len(gate_rows)}, A/A sizes {len(aa)}, missing rows {len(missing)}, "
              f"pixel checks {len(pixels)}")
        return {"scores": _rel(ctx, ctx.stage_dir / "scores.json")}
    return Stage("score", guarded(fn), "gate cells per size, worth-it cells, the A/A control, conditional cells, stats, pixels")


def _cell_ratio(ratios: List[Dict[str, Any]], size: str, name: str, arm: str, base: str) -> Optional[float]:
    vals = [r["ratio"] for r in ratios if r["size"] == size and r["set"] == name and r["arm"] == arm and r["base"] == base]
    return F.median(vals) if vals else None


def _fmt(v: Optional[float], nd: int = 4) -> str:
    return "-" if v is None else f"{v:.{nd}f}"


def _pct(v: Optional[float], nd: int = 1) -> str:
    return "-" if v is None else f"{100.0 * v:.{nd}f} %"


def _worth_cell(cell: Optional[Dict[str, Any]]) -> Tuple[str, str]:
    return ("-", "-") if cell is None else (f"{cell['worst_median']:.4f}", f"{cell['worst_hi']:.4f}")


def _gate_text(scores: Dict[str, Any], sizes: List[str]) -> List[str]:
    """The gate table: one row per scene size (the verdict unit) with the four criteria and whether the size passes."""
    by_unit = {r["unit"]: r for r in scores["gate_rows"]}
    lines = ["| size | vs draw_all median | upper | vs obj_frustum median | upper | passes |", "|---|---:|---:|---:|---:|---|"]
    for s in sizes:
        r = by_unit.get(s)
        if r is None:
            lines.append(f"| {s} | - | - | - | - | no (no cells) |")
            continue
        ok = "yes" if GATE_SPEC.unit_passes(r) else "no"
        lines.append(f"| {s} | {r['med_draw_all']:.4f} | {r['hi_draw_all']:.4f} | {r['med_obj_frustum']:.4f} | "
                     f"{r['hi_obj_frustum']:.4f} | {ok} |")
    return lines


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
        plan = ctx.out["plan"]
        full = ctx.mode == "full"
        aa = scores["aa"]
        sizes = list(plan["sizes"])
        gate_rows = scores["gate_rows"]
        reasons: List[str] = []
        status = F.aa_status(aa, sizes)
        if status is not None:
            reasons.append(f"the A/A control is outside its limits ({status})")
        if scores["missing"]:
            reasons.append(f"rows missing: {len(scores['missing'])} (first: {scores['missing'][0]})")
        have = {r["unit"] for r in gate_rows}
        absent = [s for s in sizes if s not in have]
        if absent:
            reasons.append(f"no gate cells at {', '.join(absent)}")
        result = GATE_SPEC.evaluate(gate_rows) if full else None
        report = ctx.stage_dir / "gate_summary.md"
        lines = _summary_lines(ctx, scores, aa, full, result, reasons)
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:14]))
        if ctx.mode != "full":
            # The quick run: measured rates and the fixed cost per run, for the full run's estimate (never a result).
            frame_ns: Dict[str, float] = {}
            for arm in ARMS:
                vals = [scores["per_run"][k][arm]["frame_ns"] for k in scores["per_run"] if arm in scores["per_run"][k]]
                if vals:
                    frame_ns[arm] = F.median(vals)
            fixed = [float(v["wall_s"]) - float(v["scene_ms"]["rounds_ms"]) / 1000.0 for v in ctx.out["runs"].values()]
            fixed_s = F.median(fixed)
            QUICK_RATES.parent.mkdir(parents=True, exist_ok=True)
            QUICK_RATES.write_text(json.dumps({"frame_ns": frame_ns, "fixed_s_per_run": fixed_s,
                                               "tool_sha256": CFG["tool_sha256"], "source": ctx.root.as_posix(),
                                               "sizes": ctx.p["sizes"], "note": "measured in the quick run at S10"},
                                              indent=1), encoding="utf-8")
            # The projection: sizes the quick run did not build take their recorded triangle counts (idea 166), never a KeyError.
            triangles = F.triangles_for(ctx.out["sizes"])
            proj = F.projected_minutes(frame_ns, triangles, SIZES, CFG["frames_per_sample"], int(CFG["rounds_total"]),
                                       fixed_s, ARMS, _sets("full"), _seeds("full"), triangles["S10"])
            proj.update({"tool_sha256": CFG["tool_sha256"], "fixed_s_per_run": round(fixed_s, 3),
                         "from": "this quick run's rates at S10 and its measured fixed cost per run, scaled by triangles "
                                 f"(recorded for the sizes not built: {F.TRIANGLES_RECORDED})"})
            (ctx.stage_dir / "estimate_projection.json").write_text(json.dumps(proj, indent=1), encoding="utf-8")
            print(f"  full-run projection from this quick run: {proj['minutes_unshrunk']} minutes over {proj['runs']} runs "
                  f"(before the shrink order)")
            raise Incomplete("quick run: wiring, the A/A control and the measured rates only; a quick run is never a result")
        if reasons:
            raise Incomplete("the gate is not usable, so it is not a verdict: " + "; ".join(reasons))
        # Reported arms: every arm against the gated arm, per size, walk-through mix. Winners by the config (graduated folders).
        real = {BASE_DRAW: True, BASE_FRUSTUM: True, CFG["aa_arm"]: False, REFERENCE: True, HOST_ARM: True,
                ORACLE_ARM: False, GATED: True}
        winners = {arm: CFG["winners"].get(arm) for arm in ARMS}
        notes = {CFG["aa_arm"]: "A/A twin of obj_frustum: not a method",
                 BASE_DRAW: "baseline (draw everything)",
                 BASE_FRUSTUM: "baseline (strongest per-object test)",
                 REFERENCE: "winner 168's method (a sibling winner): the stored table alone",
                 HOST_ARM: "winner 147's bins on the host: the arm that failed in winner 168's scene test",
                 ORACLE_ARM: "ORACLE, upper limit, not a method: it knows the camera path in advance",
                 GATED: "the gated arm: the stored table with the bin test in one GPU compute pass per frame (not a winner)"}
        walk = CFG["walk_set"]
        ratio: Dict[str, Dict[str, float]] = {}
        for arm in ARMS:
            ratio[arm] = {}
            for s in sizes:
                pairs = [scores["per_run"][k][arm]["frame_ns"] / scores["per_run"][k][GATED]["frame_ns"]
                         for k in scores["per_run"] if k.startswith(f"{s}_{walk}_") and arm in scores["per_run"][k]
                         and GATED in scores["per_run"][k]]
                if pairs:
                    ratio[arm][s] = F.median(pairs)
        arms_out = F.reported_rows(GATED, ARMS, ratio, real, winners, notes)
        RA.write_reported_arms(ctx.root, gated=GATED, arms=arms_out, written_by="flow",
                               evidence=f"full run: every arm timed on the gate's walk-through mix, ratio against {GATED} "
                                        "(median over the runs of each size)")
        # Breakdown of the obj_frustum baseline at the largest size, walk-through mix.
        big = sizes[-1]
        tb = [scores["per_run"][k][BASE_FRUSTUM] for k in scores["per_run"] if k.startswith(f"{big}_{walk}_")
              and BASE_FRUSTUM in scores["per_run"][k]]
        draw_us = F.median([max(t["gpu_ns"], t["submit_ns"]) for t in tb]) / 1000.0
        dec_us = F.median([t["decide_ns"] for t in tb]) / 1000.0
        shares = {name: len(paths) / sum(len(p) for p in _sets("full").values()) for name, paths in _sets("full").items()}
        BD.write_breakdown(ctx.root, {"draw": draw_us, "traversal": dec_us}, None, shares,
                           notes=f"{BASE_FRUSTUM} at {big}, walk-through mix: draw = max(GPU, submit) per frame, traversal = "
                                 "the host's per-object frustum test; medians over runs; path shares by path count",
                           unit="per_frame")
        ctx.metrics["aa_abs_error_max"] = round(max(a["aa_abs_error"] for a in aa.values()), 6)
        ctx.metrics["aa_halfwidth_max"] = round(max(a["aa_halfwidth"] for a in aa.values()), 6)
        ctx.metrics["gate_units_passed"] = result.passed
        for r in gate_rows:
            ctx.metrics[f"gpu_vs_draw_all_median_{r['unit']}"] = round(r["med_draw_all"], 5)
            ctx.metrics[f"gpu_vs_obj_frustum_median_{r['unit']}"] = round(r["med_obj_frustum"], 5)
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix())
    return Stage("summary", guarded(fn), "gate_summary.md, reported_arms.json, breakdown.json and the gate's decision")


def _summary_lines(ctx: Context, scores: Dict[str, Any], aa: Dict[str, Any], full: bool, result: Any,
                   reasons: List[str]) -> List[str]:
    mode = "FULL RUN" if full else "QUICK RUN (wiring and control only; never a result)"
    usable = "no: " + "; ".join(reasons) if reasons else "yes (the A/A control holds at every size and every gate unit is present)"
    sizes = list(ctx.p["sizes"])
    lines = [f"# Idea 174: scene table with the GPU bin test, summary ({mode})", "",
             f"Usable: {usable}", ""]
    if full:
        lines += [f"GATE: {result.verdict} ({result.detail})", ""]
    else:
        lines += ["GATE: not evaluated in a quick run (one size only; the gate needs all three sizes of a full run).", ""]
    lines += ["Plain English; percentages are of the frame. Frame time = every cost inside the timed number (the per-frame "
              "upload, the compute pass, the barrier, the draws, the host decision). Holes (wrongly hidden groups and pixels) are "
              "reported only. t147_oracle knows the camera path in advance: it is an upper limit, not a method.", ""]
    lines += [f"## Gate: {GATED} per scene size (walk-through mix; median and 95 % upper end, worst of the seeds)", ""]
    lines += _gate_text(scores, sizes)
    lines += ["", "## Is the GPU bin test worth it?", "",
              f"{GATED} against the stored table alone ({REFERENCE}, winner 168's arm), against the host bins ({HOST_ARM}) "
              f"and against the upper limit ({ORACLE_ARM}); walk-through mix, median and upper end, worst of the seeds.", "",
              f"| size | vs {REFERENCE} median | upper | vs {HOST_ARM} median | upper | vs {ORACLE_ARM} median | upper |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for s in sizes:
        w = scores["worth"].get(s, {})
        a, b = _worth_cell(w.get("vs_reference"))
        c, d = _worth_cell(w.get("vs_host"))
        e, f = _worth_cell(w.get("vs_oracle"))
        lines.append(f"| {s} | {a} | {b} | {c} | {d} | {e} | {f} |")
    lines.append("")
    for s in sizes:
        cell = scores["worth"].get(s, {}).get("vs_reference")
        lines.append("- " + (F.worth_sentence(s, cell["worst_median"]) if cell else f"{s}: no cells."))
    lines += ["", "The upper limit knows the camera path in advance: a result against it is a bound, not a result for the scene.", ""]
    lines += ["## A/A control (obj_frustum_b against obj_frustum, per size)", "",
              "| size | ratio | error from 1 | half-width | pairs | within limits |", "|---|---:|---:|---:|---:|---|"]
    for s, a in aa.items():
        lines.append(f"| {s} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | {a['pairs']} | "
                     f"{'yes' if a['ok'] else 'NO'} |")
    lines += ["", "## Per path set and scene size, every arm (frame time, what is drawn, what the pass touches)", ""]
    for name in _sets(ctx.mode):
        lines += [f"### {name} (paths: {', '.join(_sets(ctx.mode)[name])})", "",
                  "| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | triangles drawn | commands touched "
                  "by the pass | commands drawn | draw calls | groups drawn | rows beyond last band | holes (share of reference "
                  "groups) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for t in scores["table"]:
            if t["set"] != name:
                continue
            vd = _cell_ratio(scores["ratios"], t["size"], name, t["arm"], BASE_DRAW)
            vf = _cell_ratio(scores["ratios"], t["size"], name, t["arm"], BASE_FRUSTUM)
            fus = "" if t["frame_ns"] is None else f"{t['frame_ns'] / 1000:.1f}"
            label = t["arm"] + (" (ORACLE, not a method)" if t["arm"] == ORACLE_ARM else "")
            lines.append(f"| {t['size']} | {label} | {fus} | {_fmt(vd)} | {_fmt(vf)} | {t['frustum_kept']:.2f} | "
                         f"{t['triangles']:.0f} | {t['commands_touched']:.0f} | {t['commands_drawn']:.0f} | "
                         f"{t['draw_calls']:.2f} | {_fmt(t['parts'], 0)} | {_fmt(t['rows_beyond'], 2)} | "
                         f"{_pct(t['holes_share'], 3)} |")
        lines.append("")
    lines += ["## Drawn-pixel check per scene size (what each table arm really draws; reported only)", "",
              "| size | arm | hidden groups % | hidden pixels % | table-hidden groups | arm pixels | pixels only the arm shows "
              "| offlist groups |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for s, per_arm in scores.get("pixels", {}).items():
        for arm in TABLE_ARMS:
            p = per_arm.get(arm)
            if p is None:
                continue
            lines.append(f"| {s} | {arm} | {p['hidden_groups_pct']:.3f} | {p['hidden_pixels_pct']:.3f} | "
                         f"{int(p['table_hidden_groups'])} | {int(p['arm_pixels'])} | {int(p['arm_only_pixels'])} | "
                         f"{int(p['offlist_groups'])} |")
    lines += ["", "## Conditional results (decide nothing; each cell says where the arm beats both baselines and where not)", ""]
    for arm in TABLE_ARMS:
        cells = [c for c in scores["conditional"] if c["arm"] == arm]
        lines += [f"### {arm}: {F.conditional_summary(cells)}", ""]
        if cells:
            lines += ["| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |", "|---|---|---:|---:|---|"]
            for c in cells:
                lines.append(f"| {c['size']} | {c['set']} ({c['camera_turn_deg_per_frame']} deg per frame) | "
                             f"{c['median_vs_draw_all']:.4f} | {c['median_vs_obj_frustum']:.4f} | {F.cell_wording(c)} |")
            lines.append("")
    walk = CFG["walk_set"]
    lines += ["## Time per frame, percentiles over the timed rounds (walk-through mix; per frame, not per decision)", "",
              "| size | arm | p50 us | p95 us | p99 us | decide p50 us |", "|---|---|---:|---:|---:|---:|"]
    for s in sorted({k.split("_")[0] for k in scores["per_run"]}):
        for arm in ARMS:
            pr = [scores["per_run"][k][arm] for k in scores["per_run"] if k.startswith(f"{s}_{walk}_") and arm in scores["per_run"][k]]
            if pr:
                lines.append(f"| {s} | {arm} | {F.median([p['p50_ns'] for p in pr]) / 1000:.1f} | "
                             f"{F.median([p['p95_ns'] for p in pr]) / 1000:.1f} | {F.median([p['p99_ns'] for p in pr]) / 1000:.1f} | "
                             f"{F.median([p['decide_ns'] for p in pr]) / 1000:.2f} |")
    lines += ["", "## Rows missing", ""] + [f"- {m}" for m in scores["missing"]] + ([] if scores["missing"] else ["- none"])
    lines += ["", "## Notes", "",
              "- The stats columns come from one untimed pass over the first frames of each path from empty state.",
              f"- Commands touched by the pass: the entries {GATED} writes per frame (one per row entry of every kept object, "
              "zero counts included); commands drawn: the entries with a non-zero count (the draws of that frame).",
              "- Draw calls: GL draw calls per frame (one indirect multi-draw per kept object for t145, t147_gpu and the oracle; "
              "t147: one multi-draw per kept object with ranges).",
              f"- Bin tests: {HOST_ARM}'s per-object bin tests per frame; bin cone tests: the cone tests of the mixed groups' bins.",
              "- Holes are measured against the exact per-object reference (the drawn-pixel check, untimed, and the stats pass); "
              "reported only.",
              "- Rows beyond the last distance band (8 R) are counted by the tool; the table answers those as the outer band.",
              ""]
    return lines


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(sizes=SIZES, sets=CFG["sets"], seeds=CFG["seeds"]),
    quick=dict(sizes=CFG["quick"]["sizes"], sets=CFG["quick"]["sets"], seeds=CFG["quick"]["seeds"]),
)

STAGES = [source_stage(), tool_stage(), estimate_stage(), timing_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=CFG["gate"], params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    # The owner's rule (2026-11-18): no CPU network work and no CPU training. This idea has no network at all.
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN"):
        raise SystemExit("NOSP_ALLOW_CPU_TRAIN is set: refused (CPU training is never allowed)")
    PIPE.main()
