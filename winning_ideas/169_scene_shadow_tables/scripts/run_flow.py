"""
Idea 169 (scene shadow tables): one fixed sun over idea 166's scene (10, 40, 160 objects of idea 95's nine meshes). Each
object decides which of its groups to draw into the sun's shadow map from a stored table of its own mesh (one table per
mesh, filled on the GPU by this idea's tool, X169SUN1). The timed thing is the sun's shadow pass with every cost inside
(row lookup per object, draw, host decision). Baselines: draw every caster whole (shadow_all), and winner 162's tuned
per-group light-frustum test (grp_frustum_tuned, the strongest). Gated: a fixed sun. Reported beside it: a sun that
moves 0.1 and 1.0 degrees per frame (conditional results, they decide nothing). Holes (wrongly dropped casters and
differing texels) are reported only. No network anywhere in this idea.

Stages (the pipeline engine of playground/_shared):

    source     the pins; the scene sizes (triangles checked against idea 166's records); the scene, path and mesh table
               text files; the mesh table must equal configs/meshes_sun_tables.txt (non-comment lines)
    tables     the nine sun tables (pinned sha256); a missing one is refilled with the tool's fill_table (GPU, untimed)
               and must match its pin; fill_selfcheck per mesh (FILL_CHECK, reported only)
    tool       the native tool at its pin: selfcheck (renderer RTX 3080), shadow_selfcheck, scene_mixed_selfcheck
               (differing must be 0), shadow_pixels_selfcheck for the three suns (shadow_all and grp_frustum_tuned must be
               0 differing texels; t_sun reported)
    estimate   the plan of every run; the full-run minutes from the quick run's measured rates; the shrink order over
               the target; ESTIMATE_MIN printed as one line; over the limit (180 minutes) the run is refused
    timing     per run (size, sun set, seed): the tool's scene mode, four arms in shuffled rounds (GPU timer queries)
    score      per-round ratios per run; the gate's cells per size (95 % bootstrap over rounds, worst of the suns); the
               A/A control; the conditional cells of the moving sun; the stats per run
    summary    gate_summary.md; reported_arms.json; breakdown.json; the GateSpec decision (full)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
  python scripts/run_flow.py --help

A quick run (S10, seed 1337, the fixed sun and one moving sun, 20 rounds with 5 warm-up) checks the wiring, the A/A control
and the measured rates for the estimate; it is never a result and ends INCOMPLETE. A full run needs the quick run first.
Plan: .ignore/implementation/plan_scene_shadow_tables.md. Tool: playground/169_scene_shadow_tables/cpp (idea 169's own).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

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
import reported_arms as RA  # type: ignore # noqa: E402
import breakdown as BD  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from guard_report import GuardReport  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG_NAME = "scene_shadow_tables.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
SCENE_DIR = fc.REPO / CFG["scene_dir"]
TABLES_DIR = fc.REPO / CFG["tables_dir"]
MESHES: List[str] = list(CFG["meshes_pool"])
ARMS: List[str] = list(CFG["arms"])
BASE_ALL, BASE_GRP = "shadow_all", "grp_frustum_tuned"
TABLE_ARM = "t_sun"
SIZES: List[str] = list(CFG["sizes"])
SEEDS: List[int] = [int(s) for s in CFG["seeds"]]
RENDERER = CFG["renderer_required"]
QUICK_RATES = fc.REPO / "playground" / "_output" / IDEA.name / "quick" / "quick_rates.json"
LIMIT_MIN = float(CFG["estimate_limit_minutes"])
TARGET_MIN = float(CFG["estimate_target_minutes"])
DECLARED = ("DECLARED by the owner's scene-test answers (owner_decisions items 159 (o), 184 (2), 187, 190): one verdict "
            "unit per scene size; the table arm t_sun passes at every size. Wrongly dropped casters and texels are reported only.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="scene size",
    criteria=(Criterion("med_shadow_all", "<", 1.0), Criterion("hi_shadow_all", "<", 1.0),
              Criterion("med_grp_frustum_tuned", "<", 1.0), Criterion("hi_grp_frustum_tuned", "<", 1.0)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SIZES),
    model_scored=False,
    baseline="grp_frustum_tuned (idea 162's tuned per-group light-frustum test, the strongest) and shadow_all (every "
             "caster drawn whole), same tool, same device path, every cost of the table arm inside the timed frame",
    min_views_full=len(SIZES) * len(SEEDS), min_seeds_full=len(SEEDS),
    notes="a size passes when, with a fixed sun, the median over the timed rounds of the frame-time ratio is below 1 and "
          "the 95 % bootstrap upper end is below 1 against each baseline, worst of the three suns. The A/A control gates the "
          "whole run (INCOMPLETE), not a size. Holes are reported, never a criterion. Moving-sun rows are conditional only.")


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


def _repo_rel(path: Path) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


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
    """Sun set -> its camera paths (one path per size: the path only sets the frame count of a fixed sun)."""
    if mode == "quick":
        return {k: list(v) for k, v in CFG["quick"]["sets"].items()}
    return {k: [v["path"]] for k, v in CFG["sun_sets"].items()}


def _sizes(mode: str) -> List[str]:
    return list(CFG["quick"]["sizes"]) if mode == "quick" else SIZES


def _seeds(mode: str) -> List[int]:
    return [int(s) for s in (CFG["quick"]["seeds"] if mode == "quick" else SEEDS)]


def _motion(set_name: str) -> float:
    return float(CFG["sun_sets"][set_name]["motion_deg_per_frame"])


def _plan(mode: str, triangles: Dict[str, int], fixed_s: float) -> Dict[str, Any]:
    """Every run of this mode: size, sun set, path, seed. The arms, the rounds (warm-up + timed), the fixed cost per run."""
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


def _run_key(size: str, set_name: str, path: str, seed: int) -> str:
    return f"{size}_{set_name}_{path}_seed{seed}"


def _lines_with(text: str, word: str) -> List[str]:
    """The tool's lines that carry this tag word (after the tool's own '[x149]' style prefix)."""
    return [ln.strip() for ln in text.splitlines() if word in ln.split()]


def _renderer_ok(text: str) -> bool:
    return RENDERER in text


def _tables_pins() -> Dict[str, str]:
    return {_repo_rel(TABLES_DIR / f"{m}.sun.bin"): CFG["pins"][_repo_rel(TABLES_DIR / f"{m}.sun.bin")] for m in MESHES}


def _texel_scenes(ctx: Context) -> str:
    """The three scene texts, comma separated, as the tool's --scenes (the texel is the finest of the three)."""
    return ",".join(str(fc.REPO / p) for p in CFG["texel_scenes"])


# -- stages ---------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check({k: v for k, v in CFG["pins"].items() if not k.startswith(CFG["tables_dir"] + "/")})
        sizes: Dict[str, Dict[str, Any]] = {}
        scene_files: Dict[str, Dict[str, Any]] = {}
        for s in ctx.p["sizes"]:
            lay = L.read_layout(SCENE_DIR / f"{s}.json")
            if int(lay["triangles_total"]) != int(CFG["triangles_recorded"][s]):
                raise fc.StepFailed(f"{s}: {lay['triangles_total']} triangles, recorded {CFG['triangles_recorded'][s]}")
            sizes[s] = {"objects": int(lay["objects_n"]), "triangles": int(lay["triangles_total"]),
                        "layout_sha256": lay["sha256"]}
            scene = T.write_scene_text(s, build=SCENE_DIR, out=ctx.stage_dir)
            if fc.sha256_file(scene) != CFG["pins"][_repo_rel(SCENE_DIR / f"{s}.scene.txt")]:
                raise fc.StepFailed(f"{s}: the written scene text differs from idea 166's pinned text")
            paths = T.write_path_texts(s, build=SCENE_DIR, out=ctx.stage_dir)
            names = {p.name.split(".")[1]: p for p in paths}
            scene_files[s] = {"scene": _rel(ctx, scene), "paths": {n: _rel(ctx, p) for n, p in names.items()}}
        # The mesh table of the tool: one line per mesh with its sun table (the same for every size and seed).
        man = json.loads((SCENE_DIR / "scene_manifest.json").read_text(encoding="utf-8"))
        lay0 = L.read_layout(SCENE_DIR / f"{ctx.p['sizes'][0]}.json")
        lines = ["# idea 169 mesh table: index path max_group rig_x rig_y rig_z unit sun_table"]
        for k, name in enumerate(MESHES):
            pool = man["pool"][name]
            rig = " ".join(f"{float(v):.9g}" for v in pool["rig_centre"])
            table = _repo_rel(TABLES_DIR / f"{name}.sun.bin")
            lines.append(f"{k} {lay0['pool'][name]['path']} {int(CFG['max_group'])} {rig} "
                         f"{float(pool['unit_radius']):.9g} {table}")
        mesh_text = "\n".join(lines) + "\n"
        mesh_path = ctx.stage_dir / "meshes_sun_tables.txt"
        mesh_path.write_text(mesh_text, encoding="utf-8")
        committed = (fc.REPO / CFG["meshes_table"]).read_text(encoding="utf-8").splitlines()
        body_new = [ln for ln in mesh_text.splitlines() if ln.strip() and not ln.startswith("#")]
        body_old = [ln for ln in committed if ln.strip() and not ln.startswith("#")]
        if body_new != body_old:
            raise fc.StepFailed(f"{CFG['meshes_table']} differs from the mesh table written from idea 166's manifest")
        # The sun of each seed: a config value in range (the seeded rule is recomputed in tests/test_text_and_suns.py).
        suns = {}
        for seed in SEEDS:
            want = CFG["sun_seed_dirs"][str(seed)]
            try:
                F.parse_sun(want)
            except ValueError as exc:
                raise fc.StepFailed(f"seed {seed}: {exc}") from exc
            suns[str(seed)] = want
        print("  scene sizes: " + ", ".join(f"{s} {v['objects']} objects {v['triangles']} triangles"
                                           for s, v in sizes.items()))
        print("  suns: " + ", ".join(f"seed {k} -> {v}" for k, v in suns.items()))
        return {"sizes": sizes, "scene_files": scene_files, "meshes": _rel(ctx, mesh_path), "suns": suns,
                "pins_checked": len(CFG["pins"])}
    return Stage("source", guarded(fn), "the pins; the scene sizes; the scene, path and mesh table files; the seeded suns")


def tables_stage() -> Stage:
    def fn(ctx: Context):
        TABLES_DIR.mkdir(parents=True, exist_ok=True)
        mesh_table = ctx.root / ctx.out["meshes"]
        refilled: List[str] = []
        for k, name in enumerate(MESHES):
            path = TABLES_DIR / f"{name}.sun.bin"
            if not path.is_file():
                # Refill (GPU, untimed): 6 x 6 sub-directions per cell, margin 1; the result must match the pin.
                fc.run([TOOL, "--mode", "fill_table", "--meshes", mesh_table, "--mesh", str(k),
                        "--scenes", _texel_scenes(ctx), "--sub", str(CFG["table_fill"]["sub"]),
                        "--margin", str(CFG["table_fill"]["margin"]), "--out", path],
                       cwd=fc.REPO, log=ctx.stage_dir / "fill" / f"{name}.log")
                refilled.append(name)
            want = CFG["pins"][_repo_rel(path)]
            got = fc.sha256_file(path)
            if got != want:
                raise fc.StepFailed(f"ERROR: {name} sun table sha256 {got} differs from the pin {want}")
        # The fill check per mesh (untimed, 200 random sun directions): wrongly dropped groups, reported only.
        fill_lines: Dict[str, str] = {}
        for k, name in enumerate(MESHES):
            log = ctx.stage_dir / "fill_check" / f"{name}.log"
            proc = fc.run([TOOL, "--mode", "fill_selfcheck", "--meshes", mesh_table, "--mesh", str(k),
                           "--scenes", _texel_scenes(ctx), "--table", TABLES_DIR / f"{name}.sun.bin",
                           "--directions", str(CFG["fill_check"]["directions"]), "--seed", str(CFG["fill_check"]["seed"])],
                          cwd=fc.REPO, log=log)
            found = _lines_with(proc.stdout + proc.stderr, "FILL_CHECK")
            if len(found) != 1:
                raise fc.StepFailed(f"{name}: expected one FILL_CHECK line, found {len(found)}")
            fill_lines[name] = found[0]
        print(f"  tables: {len(MESHES)} pinned; refilled {len(refilled)}; FILL_CHECK lines {len(fill_lines)}")
        return {"table_paths": {n: _repo_rel(TABLES_DIR / f"{n}.sun.bin") for n in MESHES}, "pins_checked": len(MESHES),
                "refilled": refilled, "fill_check": fill_lines}
    return Stage("tables", guarded(fn), "the nine sun tables (pins; refill if missing) and the fill check per mesh")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        fc.run([TOOL, "--mode", "selfcheck"], cwd=fc.REPO, log=ctx.stage_dir / "self_check.log")
        if not _renderer_ok((ctx.stage_dir / "self_check.log").read_text(encoding="utf-8")):
            raise fc.StepFailed(f"self_check.log: the renderer is not the {RENDERER}")
        src = ctx.out
        mesh_table = ctx.root / src["meshes"]
        c = CFG["check"]
        # Shadow order check (the depth map of the sun pass drawn forward and reversed), per size.
        order_lines: Dict[str, str] = {}
        for s in ctx.p["sizes"]:
            scene = ctx.root / src["scene_files"][s]["scene"]
            proc = fc.run([TOOL, "--mode", "shadow_selfcheck", "--scene", scene, "--meshes", mesh_table,
                           "--sun", CFG["sun_seed_dirs"][str(c["seed"])]],
                          cwd=fc.REPO, log=ctx.stage_dir / f"shadow_order_{s}.log", ok_codes=(0, 1))
            found = _lines_with(proc.stdout + proc.stderr, "SHADOW_ORDER_CHECK")
            if len(found) != 1:
                raise fc.StepFailed(f"{s}: expected one SHADOW_ORDER_CHECK line, found {len(found)}")
            if int(F.kv(found[0])["differing_texels"]) != 0:
                raise fc.StepFailed(f"ERROR: {found[0]}")
            order_lines[s] = found[0]
        # Mixed-scene check: every object's own draws against its own mesh's row (0 differing, 0 count mismatches).
        scene = ctx.root / src["scene_files"][c["size"]]["scene"]
        ptxt = ctx.root / src["scene_files"][c["size"]]["paths"][c["path"]]
        proc = fc.run([TOOL, "--mode", "scene_mixed_selfcheck", "--scene", scene, "--path", ptxt, "--meshes", mesh_table,
                       "--sun", CFG["sun_seed_dirs"][str(c["seed"])], "--frames", str(c["frames"])],
                      cwd=fc.REPO, log=ctx.stage_dir / "mixed_check.log", ok_codes=(0, 1))
        mixed = _lines_with(proc.stdout + proc.stderr, "MIXED_CHECK")
        if len(mixed) != 1:
            raise fc.StepFailed(f"expected one MIXED_CHECK line, found {len(mixed)}")
        kv = F.kv(mixed[0])
        if int(kv["differing"]) != 0 or int(kv["count_mismatch"]) != 0:
            raise fc.StepFailed(f"ERROR: {mixed[0]}")
        # Shadow pixels: the depth each arm writes against the map with every caster drawn, three suns, per size.
        pixel_lines: Dict[str, List[str]] = {}
        for s in ctx.p["sizes"]:
            scene = ctx.root / src["scene_files"][s]["scene"]
            proc = fc.run([TOOL, "--mode", "shadow_pixels_selfcheck", "--scene", scene, "--meshes", mesh_table,
                           "--suns", CFG["shadow_check_suns"]],
                          cwd=fc.REPO, log=ctx.stage_dir / f"shadow_pixels_{s}.log", ok_codes=(0, 1))
            found = _lines_with(proc.stdout + proc.stderr, "SHADOW_CHECK")
            if len(found) != 3 * 3:  # three suns, three arms (shadow_all, grp_frustum_tuned, t_sun)
                raise fc.StepFailed(f"{s}: expected 9 SHADOW_CHECK lines, found {len(found)}")
            for ln in found:
                arm, pct = F.shadow_check_ok(ln)
                if arm in (BASE_ALL, BASE_GRP) and pct != 0.0:
                    raise fc.StepFailed(f"ERROR: {s}: {ln}")
            pixel_lines[s] = found
        return {"tool_name": CFG["tool"], "tool_sha256": CFG["tool_sha256"],
                "self_check": _rel(ctx, ctx.stage_dir / "self_check.log"),
                "shadow_order": order_lines, "mixed_check": mixed[0], "shadow_check": pixel_lines}
    return Stage("tool", guarded(fn), "the native tool at its pin; selfcheck, shadow order, mixed check, shadow pixels")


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
        for size, set_name, path, seed in plan["runs"]:
            frames = int(plan["sizes"][size]["frames"])
            key = _run_key(size, set_name, path, seed)
            out = run_dir / f"{key}.csv"
            stats = run_dir / f"{key}.stats.csv"
            scene = ctx.root / src["scene_files"][size]["scene"]
            ptxt = ctx.root / src["scene_files"][size]["paths"][path]
            t0 = time.time()
            fc.run([TOOL, "--mode", "scene", "--scene", scene, "--path", ptxt, "--meshes", ctx.root / src["meshes"],
                    "--sun", CFG["sun_seed_dirs"][str(seed)], "--sun-motion", repr(_motion(set_name)), "--res", "4096",
                    "--arms", ",".join(plan["arms"]), "--frames", str(frames), "--warmup", str(plan["warmup"]),
                    "--repeats", str(repeats), "--order-seed", str(seed), "--out", out, "--stats-out", stats],
                   cwd=fc.REPO, log=log_dir / f"{key}.log")
            wall = time.time() - t0
            meta, rows = F.read_rows(out.read_text(encoding="utf-8"))
            smeta, srows = F.read_rows(stats.read_text(encoding="utf-8"))
            kernel = [ln for ln in stats.read_text(encoding="utf-8").splitlines() if ln.startswith("kernel_")]
            exp = src["sizes"][size]
            guard.collect(key, "renderer", meta.get("renderer", ""), RENDERER, RENDERER in meta.get("renderer", ""),
                          "the RTX 3080 renders this run")
            guard.collect(key, "scene loaded", meta.get("objects", "?"), str(exp["objects"]),
                          int(meta.get("objects", -1)) == exp["objects"], "every object of the layout")
            timed_ok = all(sum(1 for r in rows if r["arm"] == a and r["phase"] == "timed") == repeats for a in plan["arms"])
            guard.collect(key, "timed rows", "all arms", f"{repeats} per arm", timed_ok, "every arm has its timed rounds")
            guard.collect(key, "stats rows", ",".join(sorted({r["arm"] for r in srows})), ",".join(sorted(plan["arms"])),
                          {r["arm"] for r in srows} == set(plan["arms"]), "the stats pass has every arm")
            bad_kernel = bool(kernel) and not kernel[0].split("=", 1)[1].startswith("0 ")
            guard.collect(key, "AVX2 vs scalar kernel", kernel[0] if kernel else "missing", "0 differing groups",
                          bool(kernel) and not bad_kernel, "the two kernels keep the same groups")
            outputs[key] = {"csv": _rel(ctx, out), "stats": _rel(ctx, stats), "log": _rel(ctx, log_dir / f"{key}.log"),
                            "size": size, "set": set_name, "path": path, "seed": seed, "motion": _motion(set_name),
                            "frames": frames, "rounds_s": round(F.rounds_seconds(rows, frames), 4), "wall_s": round(wall, 3)}
        guard.finish(ctx.stage_dir, fc.StepFailed, prefix="ERROR: ")
        return {"runs": outputs, "guard_report": _rel(ctx, ctx.stage_dir / "guard_report.json")}
    return Stage("timing", guarded(fn), "per run: the tool's scene mode (four arms, shuffled rounds, GPU timer queries)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        plan = ctx.out["plan"]
        runs = ctx.out["runs"]
        B, BS = int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"])
        repeats = int(plan["rounds"]) - int(plan["warmup"])
        per: Dict[str, Dict[str, Any]] = {}
        stats: Dict[str, Dict[str, Dict[str, float]]] = {}
        round_ns: Dict[str, Dict[str, List[float]]] = {}
        missing: List[str] = []
        for key, info in runs.items():
            _meta, rows = F.read_rows((ctx.root / info["csv"]).read_text(encoding="utf-8"))
            per[key] = {}
            round_ns[key] = {}
            for arm in plan["arms"]:
                timed = sorted((r for r in rows if r["arm"] == arm and r["phase"] == "timed"), key=lambda r: int(r["round"]))
                if len(timed) != repeats:
                    missing.append(f"{key} {arm} has {len(timed)} timed rows, expected {repeats}")
                    continue
                fr = [float(r["frame_ns"]) for r in timed]
                round_ns[key][arm] = fr
                per[key][arm] = {
                    "frame_ns": F.median(fr), "p50_ns": F.percentile(fr, 50), "p95_ns": F.percentile(fr, 95),
                    "p99_ns": F.percentile(fr, 99), "gpu_ns": F.median([float(r["gpu_ns_per_frame"]) for r in timed]),
                    "submit_ns": F.median([float(r["submit_ns_per_frame"]) for r in timed]),
                    "decide_ns": F.median([float(r["decide_ns_per_frame"]) for r in timed]),
                    "lookups": F.median([float(r["lookups_per_frame"]) for r in timed]),
                    "runs": F.median([float(r["runs_per_frame"]) for r in timed])}
            _smeta, srows = F.read_rows((ctx.root / info["stats"]).read_text(encoding="utf-8"))
            stats[key] = {r["arm"]: {k: float(v) for k, v in r.items() if k != "arm"} for r in srows}
        # Per-round ratios: the round's t_sun frame over the round's baseline frame (same round, same run).
        def ratios(key: str, num: str, den: str) -> List[float]:
            a, b = round_ns[key][num], round_ns[key][den]
            return [x / y for x, y in zip(a, b)]

        gate_cells: Dict[str, Dict[str, Dict[str, Any]]] = {}
        gate_rows: List[Dict[str, Any]] = []
        aa_pairs: Dict[str, List[float]] = {s: [] for s in plan["sizes"]}
        pooled: Dict[tuple, Dict[str, List[float]]] = {}
        ratio_rows: List[Dict[str, Any]] = []
        for s in plan["sizes"]:
            gate_cells[s] = {}
            for base in (BASE_ALL, BASE_GRP):
                per_seed: Dict[int, List[float]] = {}
                for key, info in runs.items():
                    if info["size"] != s or info["set"] != "fixed" or TABLE_ARM not in round_ns.get(key, {}) \
                            or base not in round_ns.get(key, {}):
                        continue
                    vals = ratios(key, TABLE_ARM, base)
                    per_seed.setdefault(int(info["seed"]), []).extend(vals)
                    ratio_rows.append({"size": s, "set": "fixed", "seed": info["seed"], "base": base, "median": F.median(vals)})
                if per_seed:
                    gate_cells[s][base] = F.seed_cells(per_seed, B, BS, f"gate|{s}|{base}")
            # A/A control: the twin over its base, every round of every fixed run at this size.
            for key, info in runs.items():
                if info["size"] == s and info["set"] == "fixed" and CFG["aa_arm"] in round_ns.get(key, {}):
                    aa_pairs[s].extend(ratios(key, CFG["aa_arm"], CFG["aa_base"]))
            # Conditional (moving sun): the same ratios, one pool per size and sun set; decides nothing.
            for key, info in runs.items():
                if info["size"] != s or info["set"] == "fixed" or TABLE_ARM not in round_ns.get(key, {}):
                    continue
                cell = pooled.setdefault((s, info["set"], TABLE_ARM), {BASE_ALL: [], BASE_GRP: []})
                cell[BASE_ALL].extend(ratios(key, TABLE_ARM, BASE_ALL))
                cell[BASE_GRP].extend(ratios(key, TABLE_ARM, BASE_GRP))
        rows = [F.size_row(s, gate_cells[s]) for s in plan["sizes"] if set(gate_cells[s]) == {BASE_ALL, BASE_GRP}]
        aa = F.aa_check({s: v for s, v in aa_pairs.items() if v}, B, BS, float(CFG["aa_ratio_max"]),
                        float(CFG["aa_half_width_max"]))
        cond = F.conditional_rows(pooled)
        # Reported arms (not gated): every arm's median round ratio against the table arm, per size, fixed sun.
        arm_ratio: Dict[str, Dict[str, float]] = {}
        for arm in ARMS:
            arm_ratio[arm] = {}
            for s in plan["sizes"]:
                vals: List[float] = []
                for key, info in runs.items():
                    if info["size"] == s and info["set"] == "fixed" and arm in round_ns.get(key, {}) \
                            and TABLE_ARM in round_ns.get(key, {}):
                        vals.extend(ratios(key, arm, TABLE_ARM))
                if vals:
                    arm_ratio[arm][s] = F.median(vals)
        def pair_median(keys: List[str], arm: str, base: str) -> Optional[float]:
            vals: List[float] = []
            for k in keys:
                if arm in round_ns.get(k, {}) and base in round_ns.get(k, {}):
                    vals.extend(ratios(k, arm, base))
            return F.median(vals) if vals else None

        table: List[Dict[str, Any]] = []
        for s in plan["sizes"]:
            for set_name in CFG["sun_sets"]:
                for arm in ARMS:
                    keys = [k for k, i in runs.items() if i["size"] == s and i["set"] == set_name]
                    vals = [stats[k][arm] for k in keys if k in stats and arm in stats[k]]
                    if not vals:
                        continue
                    t = {"size": s, "set": set_name, "arm": arm, "runs": len(vals)}
                    t["objects_drawn"] = F.median([v["objects_drawn_per_frame"] for v in vals])
                    t["groups_drawn"] = F.median([v["groups_drawn_per_frame"] for v in vals])
                    t["vs_shadow_all"] = pair_median(keys, arm, BASE_ALL)
                    t["vs_grp_frustum_tuned"] = pair_median(keys, arm, BASE_GRP)
                    t["triangles_drawn"] = F.median([v["triangles_drawn_per_frame"] for v in vals])
                    t["groups_total"] = F.median([v["groups_total_per_frame"] for v in vals])
                    t["owned_groups"] = F.median([v["owned_groups_per_frame"] for v in vals])
                    t["wrongly_dropped"] = F.median([v["wrongly_dropped_groups_per_frame"] for v in vals])
                    t["hidden_by_other"] = F.median([v["hidden_by_other_groups_per_frame"] for v in vals])
                    fr = [per[k][arm]["frame_ns"] for k in keys if k in per and arm in per[k]]
                    t["frame_ns"] = F.median(fr) if fr else None
                    t["p50_ns"] = F.median([per[k][arm]["p50_ns"] for k in keys if k in per and arm in per[k]]) if fr else None
                    t["p95_ns"] = F.median([per[k][arm]["p95_ns"] for k in keys if k in per and arm in per[k]]) if fr else None
                    t["p99_ns"] = F.median([per[k][arm]["p99_ns"] for k in keys if k in per and arm in per[k]]) if fr else None
                    t["decide_ns"] = F.median([per[k][arm]["decide_ns"] for k in keys if k in per and arm in per[k]]) if fr else None
                    t["lookups"] = F.median([per[k][arm]["lookups"] for k in keys if k in per and arm in per[k]]) if fr else None
                    table.append(t)
        scores = {"rows": rows, "cells": gate_cells, "aa": aa, "conditional": cond, "ratios": ratio_rows,
                  "arm_ratio": arm_ratio, "table": table, "shadow_check": ctx.out["shadow_check"],
                  "mixed_check": ctx.out["mixed_check"], "shadow_order": ctx.out["shadow_order"],
                  "fill_check": ctx.out["fill_check"], "missing": missing,
                  "bootstrap": {"resamples": B, "seed": BS}, "runs_scored": len(runs), "per_run": per,
                  "pct_note": "p50/p95/p99 are over the timed rounds of a run (per frame, not per decision)"}
        (ctx.stage_dir / "scores.json").write_text(json.dumps(scores, indent=1, sort_keys=True), encoding="utf-8")
        print(f"  runs scored {len(runs)}, gate rows {len(rows)}, A/A sizes {len(aa)}, conditional cells {len(cond)}, "
              f"missing rows {len(missing)}")
        return {"scores": _rel(ctx, ctx.stage_dir / "scores.json")}
    return Stage("score", guarded(fn), "per-size gate cells, the A/A control, conditional cells, stats")


def _gate_text_table(rows: List[Dict[str, Any]]) -> List[str]:
    lines = ["| scene size | median vs shadow_all | upper vs shadow_all | median vs grp_frustum_tuned | "
             "upper vs grp_frustum_tuned | size verdict |", "|---|---:|---:|---:|---:|---|"]
    for r in rows:
        ok = GATE_SPEC.unit_passes(r)
        lines.append(f"| {r['unit']} | {r['med_shadow_all']:.4f} | {r['hi_shadow_all']:.4f} | "
                     f"{r['med_grp_frustum_tuned']:.4f} | {r['hi_grp_frustum_tuned']:.4f} | {'PASS' if ok else 'FAIL'} |")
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
            result = GATE_SPEC.evaluate(rows, expected=len(SIZES))
        lines = _summary_lines(ctx, scores, rows, aa, full)
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:14]))
        if not full:
            # The quick run: measured rates and the fixed cost per run, for the full run's estimate (never a result).
            frame_ns: Dict[str, float] = {}
            fixed_keys = [k for k, i in ctx.out["runs"].items() if i["set"] == "fixed"]
            for arm in ARMS:
                vals = [scores["per_run"][k][arm]["frame_ns"] for k in fixed_keys if arm in scores["per_run"][k]]
                if vals:
                    frame_ns[arm] = F.median(vals)
            fixed = [float(ctx.out["runs"][k]["wall_s"]) - float(ctx.out["runs"][k]["rounds_s"]) for k in ctx.out["runs"]]
            fixed_s = F.median(fixed)
            QUICK_RATES.parent.mkdir(parents=True, exist_ok=True)
            QUICK_RATES.write_text(json.dumps({"frame_ns": frame_ns, "fixed_s_per_run": fixed_s,
                                               "tool_sha256": CFG["tool_sha256"], "source": ctx.root.as_posix(),
                                               "sizes": ctx.p["sizes"], "note": "measured in the quick run at S10, fixed sun"},
                                              indent=1), encoding="utf-8")
            triangles = F.triangles_for(ctx.out["sizes"])
            proj = F.projected_minutes(frame_ns, triangles, SIZES, CFG["frames_per_sample"], int(CFG["rounds_total"]),
                                       fixed_s, ARMS, _sets("full"), SEEDS, triangles["S10"])
            proj.update({"tool_sha256": CFG["tool_sha256"], "fixed_s_per_run": round(fixed_s, 3),
                         "from": "this quick run's fixed-sun rates at S10 and its measured fixed cost per run, scaled by "
                                 f"triangles (recorded for the sizes not built: {F.TRIANGLES_RECORDED})"})
            (ctx.stage_dir / "estimate_projection.json").write_text(json.dumps(proj, indent=1), encoding="utf-8")
            print(f"  full-run projection from this quick run: {proj['minutes_unshrunk']} minutes over {proj['runs']} runs "
                  f"(before the shrink order)")
            raise Incomplete("quick run: wiring, the A/A control and the measured rates only; a quick run is never a result")
        # Reported arms (not gated): the table arm is the gated arm; every other arm against it, per size, fixed sun.
        real = {BASE_ALL: True, BASE_GRP: True, CFG["aa_arm"]: False, TABLE_ARM: True}
        notes = {CFG["aa_arm"]: "A/A twin of grp_frustum_tuned: not a method",
                 BASE_ALL: "baseline (draw every caster whole)",
                 BASE_GRP: "baseline (idea 162's tuned per-group light-frustum test, the strongest)"}
        arms_out = F.reported_rows(TABLE_ARM, ARMS, scores["arm_ratio"], real, {a: None for a in ARMS}, notes)
        RA.write_reported_arms(ctx.root, gated=TABLE_ARM, arms=arms_out, written_by="flow",
                               evidence="full run: every arm timed with a fixed sun; ratio against t_sun (median over the "
                                        "timed rounds of each size's three suns)")
        big = sizes[-1]
        tb = [scores["per_run"][k][BASE_GRP] for k in scores["per_run"] if k.startswith(f"{big}_fixed_")
              and BASE_GRP in scores["per_run"][k]]
        draw_us = F.median([max(t["gpu_ns"], t["submit_ns"]) for t in tb]) / 1000.0
        dec_us = F.median([t["decide_ns"] for t in tb]) / 1000.0
        BD.write_breakdown(ctx.root, {"draw": draw_us, "traversal": dec_us}, None, {"fixed": 1.0},
                           notes=f"{BASE_GRP} at {big}, fixed sun: draw = max(GPU, submit) per frame, traversal = the host's "
                                 "per-object group test; medians over the timed rounds and suns",
                           unit="per_frame")
        if result is not None:
            ctx.metrics["aa_abs_error_max"] = round(max(a["aa_abs_error"] for a in aa.values()), 6)
            ctx.metrics["aa_halfwidth_max"] = round(max(a["aa_halfwidth"] for a in aa.values()), 6)
            for r in rows:
                ctx.metrics[f"{r['unit']}_med_shadow_all"] = round(r["med_shadow_all"], 5)
                ctx.metrics[f"{r['unit']}_med_grp_frustum_tuned"] = round(r["med_grp_frustum_tuned"], 5)
            return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
        raise Incomplete("no gate result")
    return Stage("summary", guarded(fn), "gate_summary.md, reported_arms.json, breakdown.json and the GateSpec decision")


def _summary_lines(ctx: Context, scores: Dict[str, Any], rows: List[Dict[str, Any]], aa: Dict[str, Any], full: bool) -> List[str]:
    mode = "FULL RUN" if full else "QUICK RUN (wiring and control only; never a result)"
    lines = [f"# Idea 169: scene shadow tables, summary ({mode})", "",
             "Plain English; percentages are of the shadow pass. Shadow pass time = max(GPU, submit) + decide, per frame "
             "(every cost inside: row lookup, draw, host decision). Holes (wrongly dropped casters and texels) are reported "
             "only.", "",
             "A fixed sun: an object's table row does not change between frames, so the gated arm amounts to one stored list "
             "per object. The lookup only does work in the moving-sun rows.", "",
             "grp_frustum_tuned keeps every group under a sun that covers the whole scene (the sun's frustum covers the scene "
             "box), so the group test costs time and removes nothing here.", ""]
    lines += ["## Declared gate: one verdict per scene size (t_sun, fixed sun, worst of the three suns)", ""]
    lines += _gate_text_table(rows) if rows else ["- no gate rows"]
    lines += ["", "## A/A control (grp_frustum_tuned_b against grp_frustum_tuned, per size, every round of the fixed suns)", "",
              "| size | ratio | error from 1 | half-width | rounds | within limits |", "|---|---:|---:|---:|---:|---|"]
    for s, a in aa.items():
        lines.append(f"| {s} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | {a['pairs']} | "
                     f"{'yes' if a['ok'] else 'NO'} |")
    lines += ["", "## Per size and sun: time, groups and triangles drawn, dropped casters (fixed sun = the gate)", "",
              "| size | sun set | arm | shadow pass us | p50 us | p95 us | p99 us | vs shadow_all | vs grp_frustum_tuned "
              "| objects drawn | groups drawn | triangles drawn | groups owned | wrongly dropped | hidden only by another object |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for t in scores["table"]:
        ratio_all, ratio_grp = t["vs_shadow_all"], t["vs_grp_frustum_tuned"]
        us = (lambda v: "-" if v is None else f"{v / 1000:.1f}")
        lines.append(f"| {t['size']} | {t['set']} | {t['arm']} | {us(t['frame_ns'])} | {us(t['p50_ns'])} | {us(t['p95_ns'])} | "
                     f"{us(t['p99_ns'])} | {_fmt(ratio_all)} | {_fmt(ratio_grp)} | {t['objects_drawn']:.1f} | "
                     f"{t['groups_drawn']:.1f} | {t['triangles_drawn']:.0f} | {t['owned_groups']:.1f} | "
                     f"{t['wrongly_dropped']:.2f} | {t['hidden_by_other']:.2f} |")
    lines += ["", "Decision time per frame (the host's row lookup and test, p50): "
              + "; ".join(f"{t['size']} {t['arm']} {t['set']} {t['decide_ns'] / 1000:.2f} us"
                          for t in scores["table"] if t["decide_ns"] is not None and t["arm"] == TABLE_ARM and t["set"] == "fixed")
              + ".", ""]
    lines += ["## Conditional results (moving sun; decide nothing)", ""]
    cells = scores["conditional"]
    lines += [f"- {cells_text}" for cells_text in _conditional_lines(cells)] or ["- no moving-sun cells measured"]
    lines += ["", "## Shadow check and table fill (reported; the shadow check's shadow_all and grp_frustum_tuned lines are errors "
              "when not 0)", ""]
    lines += [f"- {scores['shadow_order'][s]}" for s in scores["shadow_order"]]
    lines += [f"- {ln}" for s in scores["shadow_check"] for ln in scores["shadow_check"][s]]
    lines += [f"- {scores['mixed_check']}"]
    lines += [f"- {line}" for line in scores["fill_check"].values()]
    lines += ["", "## Rows missing", ""] + [f"- {m}" for m in scores["missing"]] + ([] if scores["missing"] else ["- none"])
    lines += ["", "## Notes", "",
              "- The shadow pass of every arm is timed with its own draws; the stats pass is untimed (one fixed sun: one pass).",
              "- Wrongly dropped casters: groups dropped that own a texel of the full scene's sun map (reported only).",
              "- Hidden only by another object: groups dropped that own a texel alone but not in the full scene (listed apart).",
              "- The fill check (200 random directions per mesh, seed 169) counts wrongly dropped groups of the stored tables: reported only.",
              ""]
    return lines


def _conditional_lines(cells: List[Dict[str, Any]]) -> List[str]:
    out = []
    for name in CFG["conditional_sets"]:
        sub = [c for c in cells if c["set"] == name]
        motion = _motion(name)
        out.append(f"sun turn {motion} deg per frame: " + F.conditional_summary(sub))
        for c in sub:
            out.append(f"{F.cell_wording(c, f'{motion} deg per frame')}: median vs shadow_all {c['median_vs_shadow_all']:.4f}, "
                       f"vs grp_frustum_tuned {c['median_vs_grp_frustum_tuned']:.4f}")
    return out


def _fmt(v: Optional[float], nd: int = 4) -> str:
    return "-" if v is None else f"{v:.{nd}f}"


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(sizes=SIZES, sun_sets=CFG["sun_sets"], seeds=SEEDS),
    quick=dict(sizes=CFG["quick"]["sizes"], sets=CFG["quick"]["sets"], seeds=CFG["quick"]["seeds"]),
)

STAGES = [source_stage(), tables_stage(), tool_stage(), estimate_stage(), timing_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=CFG["gate"], params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    # The owner's rule (2026-11-18): no CPU network work and no CPU training. This idea has no network at all.
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN"):
        raise SystemExit("NOSP_ALLOW_CPU_TRAIN is set: refused (CPU training is never allowed)")
    PIPE.main()
