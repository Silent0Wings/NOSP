"""
Idea 229 (scene shadow fair baseline): winner 169's shadow tables against a fair per-group baseline. Plan:
.ignore/implementation/plan_229_scene_shadow_fair_baseline.md (decision 384).

Idea 169's flow, adapted:
  - the tables stage never refills: it pins and checks the nine sun tables that idea 169 wrote; a missing or changed file
    ends the run INCOMPLETE with its path. The scene, path and mesh-table texts that idea 169's source stage wrote are
    pinned and read by path (never written here).
  - five timed arms: shadow_all, grp_frustum_tuned (the old baseline, reported), grp_frustum_tuned_md (the fair baseline,
    gated: one glMultiDrawElements per object), grp_frustum_tuned_md_b (its A/A twin), t_sun (the table arm).
  - the gate: per scene size, worst of the three seeded suns, t_sun against grp_frustum_tuned_md AND against shadow_all
    (median below 1, 95 % upper end below 1); the A/A control within the limits in the config. grp_frustum_tuned is
    reported beside the gate (t_sun against it, and grp_frustum_tuned_md against it), never gated.
  - the summary leads with the deciding number per size and prints the time by part of each arm (GPU pass, submit,
    decision on the host) with shares.
The tool is this idea's own (cpp/, built into build-variants/x229). Nothing is trained, nothing is refilled, no random
numbers: the suns come from the config.

Stages (the pipeline engine of playground/_shared):
    source     the pins; the scene sizes (triangles checked against idea 166's records); the scene and path texts and the
               mesh table of idea 169's source stage (pinned, read); the seeded suns
    tables     the nine sun tables of idea 169 (pinned sha256); never refilled
    tool       the native tool at its pin: selfcheck (renderer RTX 3080), shadow_selfcheck, scene_mixed_selfcheck
               (differing must be 0), shadow_pixels_selfcheck (shadow_all, grp_frustum_tuned and grp_frustum_tuned_md must
               be 0 differing texels; t_sun reported), the MD_FLAGS_CHECK lines of that mode (the two per-group arms draw the same groups),
               fill_selfcheck per mesh (reported only)
    estimate   the plan of every run; the full-run minutes from the quick run's measured rates; the shrink order over
               the target; ESTIMATE_MIN printed; over the limit the run is refused
    timing     per run (size, sun set, seed): the tool's scene mode, five arms in shuffled rounds (GPU timer queries)
    score      per-round ratios per run; the gate's cells per size; the A/A control; the reported ratios; the conditional
               cells of the moving sun; the time by part per arm
    summary    gate_summary.md; reported_arms.json; breakdown.json; the GateSpec decision (full)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
  python scripts/run_flow.py --help

A quick run (S10, seed 1337, the fixed sun and one moving sun, 20 rounds with 5 warm-up) checks the wiring, the A/A control
and the measured rates for the estimate; it is never a result and ends INCOMPLETE. A full run needs the quick run first.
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
import reported_arms as RA  # type: ignore # noqa: E402
import breakdown as BD  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from guard_report import GuardReport  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG_NAME = "scene_shadow_fair.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
SCENE_DIR = fc.REPO / CFG["scene_dir"]
TABLES_DIR = fc.REPO / CFG["tables_dir"]
T169 = fc.REPO / CFG["idea169_out"]
MESHES: List[str] = list(CFG["meshes_pool"])
ARMS: List[str] = list(CFG["arms"])
BASE_ALL = "shadow_all"
BASE_MD = "grp_frustum_tuned_md"      # the fair baseline (gated)
BASE_OLD = "grp_frustum_tuned"        # the old baseline (reported, never gated)
AA_ARM = "grp_frustum_tuned_md_b"     # the A/A twin of the fair baseline
TABLE_ARM = "t_sun"
SIZES: List[str] = list(CFG["sizes"])
SEEDS: List[int] = [int(s) for s in CFG["seeds"]]
RENDERER = CFG["renderer_required"]
QUICK_RATES = fc.REPO / "playground" / "_output" / IDEA.name / "quick" / "quick_rates.json"
LIMIT_MIN = float(CFG["estimate_limit_minutes"])
TARGET_MIN = float(CFG["estimate_target_minutes"])
DECLARED = ("Gate from plan section 3 (owner's pick, decision 384): the table arm t_sun passes at every scene size (S10, S40, "
            "S160) against grp_frustum_tuned_md and against shadow_all, worst of the three suns; the A/A control of the fair "
            "baseline within the limits in the config; wrongly dropped casters are reported only.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="scene size",
    criteria=(Criterion("med_shadow_all", "<", 1.0), Criterion("hi_shadow_all", "<", 1.0),
              Criterion("med_grp_frustum_tuned_md", "<", 1.0), Criterion("hi_grp_frustum_tuned_md", "<", 1.0)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(SIZES),
    model_scored=False,
    baseline="grp_frustum_tuned_md (the fair per-group baseline: the tuned per-group light-frustum test with one multi-draw "
             "per object) and shadow_all (every caster drawn whole), same tool, same device path, every cost of the table arm "
             "inside the timed frame",
    min_views_full=len(SIZES) * len(SEEDS), min_seeds_full=len(SEEDS),
    notes="a size passes when, with a fixed sun, the median over the timed rounds of the frame-time ratio is below 1 and the "
          "95 % bootstrap upper end is below 1 against each gate baseline, worst of the three suns. The A/A control gates the "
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
    """Path relative to the run's folder when possible, else to the repository."""
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _repo_rel(path: Path) -> str:
    """Repository-relative path (forward slashes) of a file inside the repository."""
    return Path(path).relative_to(fc.REPO).as_posix()


def _source_keys() -> List[str]:
    """The pins of the source stage: idea 166's scene files, idea 95's meshes, idea 169's scene, path and mesh-table texts,
    and this idea's mesh table. The sun tables (tables stage) and the tool source (tool stage) have their own stages."""
    return [k for k in CFG["pins"] if not k.startswith(CFG["tables_dir"] + "/") and k != CFG["tool_source"]]


def _pin_problems(keys: List[str]) -> List[str]:
    """Each pinned file: no pin yet (an empty pin), missing, or changed (its sha256 is not the pin). Text, one per file."""
    out: List[str] = []
    for rel in keys:
        want = CFG["pins"].get(rel, "")
        path = fc.REPO / rel
        if not want:
            out.append(f"{rel}: no pin yet (fill it in configs/{CONFIG_NAME})")
        elif not path.is_file():
            out.append(f"{rel}: missing")
        elif fc.sha256_file(path) != want:
            out.append(f"{rel}: changed (its sha256 differs from the pin)")
    return out


def _require(problems: List[str], what: str) -> None:
    """INCOMPLETE with every problem and its path; nothing is refilled or guessed."""
    if problems:
        raise Incomplete(f"INCOMPLETE: {what}: " + "; ".join(problems))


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
    """The folder key of one run: size, sun set, path and seed."""
    return f"{size}_{set_name}_{path}_seed{seed}"


def _lines_with(text: str, word: str) -> List[str]:
    """The tool's lines that carry this tag word (after the tool's own '[x229]' style prefix)."""
    return [ln.strip() for ln in text.splitlines() if word in ln.split()]


def _renderer_ok(text: str) -> bool:
    """True when the self-check log names the required renderer."""
    return RENDERER in text


def _texel_scenes() -> str:
    """The three scene texts, comma separated, as the tool's --scenes (the texel is the finest of the three)."""
    return ",".join(str(fc.REPO / p) for p in CFG["texel_scenes"])


def _shadow_suns() -> List[str]:
    """The suns of the shadow checks (config string, ';' separated)."""
    return [s for s in CFG["shadow_check_suns"].split(";") if s]


# -- stages ---------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _require(_pin_problems(_source_keys()),
                 "pinned inputs (idea 166's scene, idea 95's meshes, idea 169's scene, path and mesh-table texts, this "
                 "idea's mesh table) are unpinned, missing or changed")
        sizes: Dict[str, Dict[str, Any]] = {}
        for s in ctx.p["sizes"]:
            lay = L.read_layout(SCENE_DIR / f"{s}.json")
            if int(lay["triangles_total"]) != int(CFG["triangles_recorded"][s]):
                raise fc.StepFailed(f"{s}: {lay['triangles_total']} triangles, recorded {CFG['triangles_recorded'][s]}")
            sizes[s] = {"objects": int(lay["objects_n"]), "triangles": int(lay["triangles_total"]),
                        "layout_sha256": lay["sha256"]}
        # Idea 169's written texts (read by path; pinned above): scene text and the mix_1 path text per size.
        scene_files = {s: {"scene": _repo_rel(T169 / f"{s}.scene.txt"), "paths": {"mix_1": _repo_rel(T169 / f"{s}.mix_1.path.txt")}}
                       for s in ctx.p["sizes"]}
        # The mesh table of the tool must hold the same rows as idea 169's (the table paths are the nine pinned sun tables).
        ours = [ln for ln in (fc.REPO / CFG["meshes_table"]).read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.startswith("#")]
        theirs = [ln for ln in (T169 / "meshes_sun_tables.txt").read_text(encoding="utf-8").splitlines()
                  if ln.strip() and not ln.startswith("#")]
        if ours != theirs:
            raise fc.StepFailed(f"{CFG['meshes_table']} differs from idea 169's mesh table (non-comment lines)")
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
        return {"sizes": sizes, "scene_files": scene_files, "meshes": CFG["meshes_table"], "suns": suns,
                "pins_checked": len(_source_keys())}
    return Stage("source", guarded(fn), "the pins; the scene sizes; idea 169's scene, path and mesh-table texts (read); the seeded suns")


def tables_stage() -> Stage:
    def fn(ctx: Context):
        keys = [_repo_rel(TABLES_DIR / f"{m}.sun.bin") for m in MESHES]
        _require(_pin_problems(keys),
                 "the nine sun tables of idea 169 are missing or changed (this flow never refills them: run idea 169's tables "
                 "stage first if one is missing)")
        return {"table_paths": {n: _repo_rel(TABLES_DIR / f"{n}.sun.bin") for n in MESHES}, "pins_checked": len(keys)}
    return Stage("tables", guarded(fn), "the nine sun tables of idea 169: pinned and checked, never refilled")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        _require(_pin_problems([CFG["tool_source"]]), "the tool source is unpinned, missing or changed")
        if not TOOL.is_file():
            raise Incomplete(f"INCOMPLETE: {CFG['tool']} is not built; build it with playground\\{IDEA.name}\\cpp\\build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"INCOMPLETE: tool_sha256 is empty in configs/{CONFIG_NAME}; pin the built tool")
        got = fc.sha256_file(TOOL)
        if got != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {got}, pinned {CFG['tool_sha256']}")
        fc.run([TOOL, "--mode", "selfcheck"], cwd=fc.REPO, log=ctx.stage_dir / "self_check.log")
        if not _renderer_ok((ctx.stage_dir / "self_check.log").read_text(encoding="utf-8")):
            raise fc.StepFailed(f"self_check.log: the renderer is not the {RENDERER}")
        src = ctx.out
        mesh_table = fc.REPO / src["meshes"]
        c = CFG["check"]
        suns_check = _shadow_suns()
        # Shadow order check (the depth map of the sun pass drawn forward and reversed), per size.
        order_lines: Dict[str, str] = {}
        for s in ctx.p["sizes"]:
            scene = fc.REPO / src["scene_files"][s]["scene"]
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
        scene = fc.REPO / src["scene_files"][c["size"]]["scene"]
        ptxt = fc.REPO / src["scene_files"][c["size"]]["paths"][c["path"]]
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
        flag_lines: Dict[str, List[str]] = {}
        want_lines = len(suns_check) * len(CFG["shadow_check_arms"])
        for s in ctx.p["sizes"]:
            scene = fc.REPO / src["scene_files"][s]["scene"]
            proc = fc.run([TOOL, "--mode", "shadow_pixels_selfcheck", "--scene", scene, "--meshes", mesh_table,
                           "--suns", CFG["shadow_check_suns"]],
                          cwd=fc.REPO, log=ctx.stage_dir / f"shadow_pixels_{s}.log", ok_codes=(0, 1))
            found = _lines_with(proc.stdout + proc.stderr, "SHADOW_CHECK")
            if len(found) != want_lines:
                raise fc.StepFailed(f"{s}: expected {want_lines} SHADOW_CHECK lines, found {len(found)}")
            for ln in found:
                arm, pct = F.shadow_check_ok(ln)
                if arm in (BASE_ALL, BASE_OLD, BASE_MD) and pct != 0.0:
                    raise fc.StepFailed(f"ERROR: {s}: {ln}")
            pixel_lines[s] = found
            # Group check (the tool prints it in this mode, one line per sun): the fair baseline draws exactly the groups
            # the old baseline draws.
            flags = _lines_with(proc.stdout + proc.stderr, "MD_FLAGS_CHECK")
            flag_lines[s] = flags
            if len(flags) != len(suns_check):
                raise fc.StepFailed(f"{s}: expected {len(suns_check)} MD_FLAGS_CHECK lines, found {len(flags)}")
            for ln in flags:
                if int(F.kv(ln)["differing_flags"]) != 0:
                    raise fc.StepFailed(f"ERROR: {s}: the two per-group arms draw different groups: {ln}")
        # Fill check per mesh (reported only, never a criterion): wrongly dropped groups of idea 169's stored tables.
        fill_lines: Dict[str, str] = {}
        for k, name in enumerate(MESHES):
            proc = fc.run([TOOL, "--mode", "fill_selfcheck", "--meshes", mesh_table, "--mesh", str(k),
                           "--scenes", _texel_scenes(), "--table", TABLES_DIR / f"{name}.sun.bin",
                           "--directions", str(CFG["fill_check"]["directions"]), "--seed", str(CFG["fill_check"]["seed"])],
                          cwd=fc.REPO, log=ctx.stage_dir / "fill_check" / f"{name}.log")
            found = _lines_with(proc.stdout + proc.stderr, "FILL_CHECK")
            if len(found) != 1:
                raise fc.StepFailed(f"{name}: expected one FILL_CHECK line, found {len(found)}")
            fill_lines[name] = found[0]
        return {"tool_name": CFG["tool"], "tool_sha256": CFG["tool_sha256"],
                "self_check": _rel(ctx, ctx.stage_dir / "self_check.log"),
                "shadow_order": order_lines, "mixed_check": mixed[0], "group_check": flag_lines,
                "shadow_check": pixel_lines, "fill_check": fill_lines}
    return Stage("tool", guarded(fn), "the native tool at its pin; selfcheck, shadow order, mixed check, group hash, shadow pixels, fill check")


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
            scene = fc.REPO / src["scene_files"][size]["scene"]
            ptxt = fc.REPO / src["scene_files"][size]["paths"][path]
            t0 = time.time()
            fc.run([TOOL, "--mode", "scene", "--scene", scene, "--path", ptxt, "--meshes", fc.REPO / src["meshes"],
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
    return Stage("timing", guarded(fn), "per run: the tool's scene mode (five arms, shuffled rounds, GPU timer queries)")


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
                gpu = [float(r["gpu_ns_per_frame"]) for r in timed]
                submit = [float(r["submit_ns_per_frame"]) for r in timed]
                per[key][arm] = {
                    "frame_ns": F.median(fr), "p50_ns": F.percentile(fr, 50), "p95_ns": F.percentile(fr, 95),
                    "p99_ns": F.percentile(fr, 99), "gpu_ns": F.median(gpu), "submit_ns": F.median(submit),
                    "draw_ns": F.median([max(g, s) for g, s in zip(gpu, submit)]),
                    "decide_ns": F.median([float(r["decide_ns_per_frame"]) for r in timed]),
                    "lookups": F.median([float(r["lookups_per_frame"]) for r in timed]),
                    "runs": F.median([float(r["runs_per_frame"]) for r in timed])}
            _smeta, srows = F.read_rows((ctx.root / info["stats"]).read_text(encoding="utf-8"))
            stats[key] = {r["arm"]: {k: float(v) for k, v in r.items() if k != "arm"} for r in srows}

        # Per-round ratios: the round's numerator frame over the round's baseline frame (same round, same run).
        def ratios(key: str, num: str, den: str) -> List[float]:
            a, b = round_ns[key][num], round_ns[key][den]
            return [x / y for x, y in zip(a, b)]

        def pair_median(keys: List[str], arm: str, base: str) -> Optional[float]:
            vals: List[float] = []
            for k in keys:
                if arm in round_ns.get(k, {}) and base in round_ns.get(k, {}):
                    vals.extend(ratios(k, arm, base))
            return F.median(vals) if vals else None

        def med_of(keys: List[str], arm: str, field: str) -> Optional[float]:
            vals = [per[k][arm][field] for k in keys if k in per and arm in per[k]]
            return F.median(vals) if vals else None

        gate_cells: Dict[str, Dict[str, Dict[str, Any]]] = {}
        gate_rows: List[Dict[str, Any]] = []
        aa_pairs: Dict[str, List[float]] = {s: [] for s in plan["sizes"]}
        pooled: Dict[tuple, Dict[str, List[float]]] = {}
        ratio_rows: List[Dict[str, Any]] = []
        for s in plan["sizes"]:
            gate_cells[s] = {}
            for base in F.GATE_BASES:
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
            # A/A control: the twin over its base (grp_frustum_tuned_md), every round of every fixed run at this size.
            for key, info in runs.items():
                if info["size"] == s and info["set"] == "fixed" and AA_ARM in round_ns.get(key, {}):
                    aa_pairs[s].extend(ratios(key, AA_ARM, BASE_MD))
            # Conditional (moving sun): the same ratios, one pool per size and sun set; decides nothing.
            for key, info in runs.items():
                if info["size"] != s or info["set"] == "fixed" or TABLE_ARM not in round_ns.get(key, {}):
                    continue
                cell = pooled.setdefault((s, info["set"], TABLE_ARM), {BASE_ALL: [], BASE_MD: []})
                cell[BASE_ALL].extend(ratios(key, TABLE_ARM, BASE_ALL))
                cell[BASE_MD].extend(ratios(key, TABLE_ARM, BASE_MD))
        rows = [F.size_row(s, gate_cells[s]) for s in plan["sizes"] if set(gate_cells[s]) == set(F.GATE_BASES)]
        aa = F.aa_check({s: v for s, v in aa_pairs.items() if v}, B, BS, float(CFG["aa_ratio_max"]),
                        float(CFG["aa_half_width_max"]))
        cond = F.conditional_rows(pooled)
        fixed_keys = {s: [k for k, i in runs.items() if i["size"] == s and i["set"] == "fixed"] for s in plan["sizes"]}
        # Reported beside the gate, never gated: t_sun and grp_frustum_tuned_md, each against the old baseline, per size.
        old_ratio = {s: {"t_sun": pair_median(fixed_keys[s], TABLE_ARM, BASE_OLD),
                         "md": pair_median(fixed_keys[s], BASE_MD, BASE_OLD)} for s in plan["sizes"]}
        # Every arm's median round ratio against the table arm, per size, fixed sun (reported).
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
        table: List[Dict[str, Any]] = []
        for s in plan["sizes"]:
            for set_name in CFG["sun_sets"]:
                keys_set = [k for k, i in runs.items() if i["size"] == s and i["set"] == set_name]
                for arm in ARMS:
                    vals = [stats[k][arm] for k in keys_set if k in stats and arm in stats[k]]
                    if not vals:
                        continue
                    t = {"size": s, "set": set_name, "arm": arm, "runs": len(vals)}
                    t["objects_drawn"] = F.median([v["objects_drawn_per_frame"] for v in vals])
                    t["groups_drawn"] = F.median([v["groups_drawn_per_frame"] for v in vals])
                    t["vs_shadow_all"] = pair_median(keys_set, arm, BASE_ALL)
                    t["vs_md"] = pair_median(keys_set, arm, BASE_MD)
                    t["vs_old"] = pair_median(keys_set, arm, BASE_OLD)
                    t["triangles_drawn"] = F.median([v["triangles_drawn_per_frame"] for v in vals])
                    t["groups_total"] = F.median([v["groups_total_per_frame"] for v in vals])
                    t["owned_groups"] = F.median([v["owned_groups_per_frame"] for v in vals])
                    t["wrongly_dropped"] = F.median([v["wrongly_dropped_groups_per_frame"] for v in vals])
                    t["hidden_by_other"] = F.median([v["hidden_by_other_groups_per_frame"] for v in vals])
                    t["frame_ns"] = med_of(keys_set, arm, "frame_ns")
                    t["p50_ns"] = med_of(keys_set, arm, "p50_ns")
                    t["p95_ns"] = med_of(keys_set, arm, "p95_ns")
                    t["p99_ns"] = med_of(keys_set, arm, "p99_ns")
                    t["gpu_ns"] = med_of(keys_set, arm, "gpu_ns")
                    t["submit_ns"] = med_of(keys_set, arm, "submit_ns")
                    t["draw_ns"] = med_of(keys_set, arm, "draw_ns")
                    t["decide_ns"] = med_of(keys_set, arm, "decide_ns")
                    t["lookups"] = med_of(keys_set, arm, "lookups")
                    table.append(t)
        scores = {"rows": rows, "cells": gate_cells, "aa": aa, "conditional": cond, "ratios": ratio_rows,
                  "old_ratio": old_ratio, "arm_ratio": arm_ratio, "table": table, "shadow_check": ctx.out["shadow_check"],
                  "mixed_check": ctx.out["mixed_check"], "shadow_order": ctx.out["shadow_order"],
                  "group_check": ctx.out["group_check"], "fill_check": ctx.out["fill_check"], "missing": missing,
                  "bootstrap": {"resamples": B, "seed": BS}, "runs_scored": len(runs), "per_run": per,
                  "pct_note": "p50/p95/p99 are over the timed rounds of a run (per frame, not per decision)"}
        (ctx.stage_dir / "scores.json").write_text(json.dumps(scores, indent=1, sort_keys=True), encoding="utf-8")
        print(f"  runs scored {len(runs)}, gate rows {len(rows)}, A/A sizes {len(aa)}, conditional cells {len(cond)}, "
              f"missing rows {len(missing)}")
        return {"scores": _rel(ctx, ctx.stage_dir / "scores.json")}
    return Stage("score", guarded(fn), "per-size gate cells, the A/A control, reported ratios, conditional cells, time by part")


def _gate_text_table(rows: List[Dict[str, Any]]) -> List[str]:
    """The gate table: per scene size, the two gate baselines (median and 95 % upper end), and the size verdict."""
    lines = ["| scene size | median vs shadow_all | upper vs shadow_all | median vs grp_frustum_tuned_md | "
             "upper vs grp_frustum_tuned_md | size verdict |", "|---|---:|---:|---:|---:|---|"]
    for r in rows:
        ok = GATE_SPEC.unit_passes(r)
        lines.append(f"| {r['unit']} | {r['med_shadow_all']:.4f} | {r['hi_shadow_all']:.4f} | "
                     f"{r['med_grp_frustum_tuned_md']:.4f} | {r['hi_grp_frustum_tuned_md']:.4f} | {'PASS' if ok else 'FAIL'} |")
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
        print("\n".join(lines[:12]))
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
        big = sizes[-1]
        tb = [scores["per_run"][k][BASE_MD] for k in scores["per_run"] if k.startswith(f"{big}_fixed_")
              and BASE_MD in scores["per_run"][k]]
        RA.write_reported_arms(ctx.root, gated=TABLE_ARM,
                               arms=F.reported_rows(TABLE_ARM, ARMS, scores["arm_ratio"],
                                                    {BASE_ALL: True, BASE_MD: True, BASE_OLD: True, AA_ARM: False, TABLE_ARM: True},
                                                    {a: None for a in ARMS},
                                                    {AA_ARM: "A/A twin of grp_frustum_tuned_md: not a method",
                                                     BASE_ALL: "baseline (draw every caster whole)",
                                                     BASE_MD: "fair baseline (tuned per-group test, one multi-draw per object)",
                                                     BASE_OLD: "old baseline (tuned per-group test, one draw per run of groups): reported only"}),
                               written_by="flow",
                               evidence="full run: every arm timed with a fixed sun; ratio against t_sun (median over the "
                                        "timed rounds of each size's three suns)")
        draw_us = F.median([t["draw_ns"] for t in tb]) / 1000.0
        dec_us = F.median([t["decide_ns"] for t in tb]) / 1000.0
        BD.write_breakdown(ctx.root, {"draw": draw_us, "traversal": dec_us}, None, {"fixed": 1.0},
                           notes=f"{BASE_MD} (the fair baseline) at {big}, fixed sun: draw = max(GPU, submit) per frame, "
                                 "traversal = the host's per-object group test; medians over the timed rounds and suns",
                           unit="per_frame")
        if result is not None:
            ctx.metrics["aa_abs_error_max"] = round(max(a["aa_abs_error"] for a in aa.values()), 6)
            ctx.metrics["aa_halfwidth_max"] = round(max(a["aa_halfwidth"] for a in aa.values()), 6)
            for r in rows:
                ctx.metrics[f"{r['unit']}_med_shadow_all"] = round(r["med_shadow_all"], 5)
                ctx.metrics[f"{r['unit']}_med_grp_frustum_tuned_md"] = round(r["med_grp_frustum_tuned_md"], 5)
            return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
        raise Incomplete("no gate result")
    return Stage("summary", guarded(fn), "gate_summary.md, reported_arms.json, breakdown.json and the GateSpec decision")


def _summary_lines(ctx: Context, scores: Dict[str, Any], rows: List[Dict[str, Any]], aa: Dict[str, Any], full: bool) -> List[str]:
    """The summary text: the deciding number per size first, then the gate, the A/A control, the time by part, the rest."""
    mode = "FULL RUN" if full else "QUICK RUN (wiring and control only; never a result)"
    lines = [f"# Idea 229: scene shadow fair baseline, summary ({mode})", "",
             "Plain English; percentages are of the shadow pass. Shadow pass time = max(GPU, submit) + decide, per frame "
             "(every cost inside: row lookup, draw, host decision). Holes (wrongly dropped casters and texels) are reported "
             "only.", ""]
    lines += ["## Deciding number per scene size (t_sun, fixed sun, worst of the three seeded suns; the median over the timed "
              "rounds, and the 95 % upper end)", ""]
    if rows:
        for r in rows:
            verdict = "PASS" if GATE_SPEC.unit_passes(r) else "FAIL"
            lines.append(f"- {r['unit']}: against grp_frustum_tuned_md median {r['med_grp_frustum_tuned_md']:.4f} "
                         f"(upper end {r['hi_grp_frustum_tuned_md']:.4f}); against shadow_all median {r['med_shadow_all']:.4f} "
                         f"(upper end {r['hi_shadow_all']:.4f}); size {verdict}.")
    else:
        lines.append("- no gate rows")
    lines += ["", "A fixed sun: an object's table row does not change between frames, so the gated arm amounts to one stored list "
              "per object. The lookup only does work in the moving-sun rows.", ""]
    lines += ["## Declared gate: one verdict per scene size, against grp_frustum_tuned_md and shadow_all", ""]
    lines += _gate_text_table(rows) if rows else ["- no gate rows"]
    lines += ["", "## A/A control (grp_frustum_tuned_md_b against grp_frustum_tuned_md, per size, every round of the fixed suns)", "",
              "| size | ratio | error from 1 | half-width | rounds | within limits |", "|---|---:|---:|---:|---:|---|"]
    for s, a in aa.items():
        lines.append(f"| {s} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | {a['pairs']} | "
                     f"{'yes' if a['ok'] else 'NO'} |")
    lines += ["", "## Reported beside the gate, never gated: the old baseline grp_frustum_tuned (fixed sun)", "",
              "| size | t_sun against grp_frustum_tuned | grp_frustum_tuned_md against grp_frustum_tuned |", "|---|---:|---:|"]
    for s, o in scores["old_ratio"].items():
        lines.append(f"| {s} | {_fmt(o['t_sun'])} | {_fmt(o['md'])} |")
    lines += ["", "## Time by part of each arm (fixed sun, median over the three suns, microseconds per frame)", "",
              "The shadow pass is the draw part (max of the GPU pass and the submit) plus the host's decision. Shares are of their sum.",
              "", "| size | arm | GPU pass us | submit us | draw part us | decision us | shadow pass us | share draw | share decision |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for t in scores["table"]:
        if t["set"] != "fixed" or t["draw_ns"] is None or t["decide_ns"] is None:
            continue
        total = t["draw_ns"] + t["decide_ns"]
        share_draw = 100.0 * t["draw_ns"] / total if total > 0 else float("nan")
        share_dec = 100.0 * t["decide_ns"] / total if total > 0 else float("nan")
        lines.append(f"| {t['size']} | {t['arm']} | {_us(t['gpu_ns'])} | {_us(t['submit_ns'])} | {_us(t['draw_ns'])} | "
                     f"{_us(t['decide_ns'])} | {_us(t['frame_ns'])} | {share_draw:.1f} % | {share_dec:.1f} % |")
    lines += ["", "## Per size and sun: time, groups and triangles drawn, dropped casters", "",
              "| size | sun set | arm | shadow pass us | p50 us | p95 us | p99 us | vs shadow_all | vs grp_frustum_tuned_md "
              "| vs grp_frustum_tuned | objects drawn | groups drawn | triangles drawn | groups owned | wrongly dropped | hidden only by another object |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for t in scores["table"]:
        lines.append(f"| {t['size']} | {t['set']} | {t['arm']} | {_us(t['frame_ns'])} | {_us(t['p50_ns'])} | {_us(t['p95_ns'])} | "
                     f"{_us(t['p99_ns'])} | {_fmt(t['vs_shadow_all'])} | {_fmt(t['vs_md'])} | {_fmt(t['vs_old'])} | "
                     f"{t['objects_drawn']:.1f} | {t['groups_drawn']:.1f} | {t['triangles_drawn']:.0f} | "
                     f"{t['owned_groups']:.1f} | {t['wrongly_dropped']:.2f} | {t['hidden_by_other']:.2f} |")
    lines += ["", "## Conditional results (moving sun; decide nothing)", ""]
    lines += [f"- {cells_text}" for cells_text in _conditional_lines(scores["conditional"])] or ["- no moving-sun cells measured"]
    lines += ["", "## Checks and table fill (reported; the shadow pixel lines of shadow_all, grp_frustum_tuned and "
              "grp_frustum_tuned_md are errors when not 0)", ""]
    lines += [f"- {scores['shadow_order'][s]}" for s in scores["shadow_order"]]
    lines += [f"- {ln}" for s in scores["shadow_check"] for ln in scores["shadow_check"][s]]
    lines += [f"- {scores['mixed_check']}", f"- {scores['group_check']}"]
    lines += [f"- {line}" for line in scores["fill_check"].values()]
    lines += ["", "## Rows missing", ""] + [f"- {m}" for m in scores["missing"]] + ([] if scores["missing"] else ["- none"])
    lines += ["", "## Notes", "",
              "- grp_frustum_tuned_md draws the same kept runs as grp_frustum_tuned, with one glMultiDrawElements per object; its "
              "count and offset arrays are built inside its timed decision.",
              "- The shadow pass of every arm is timed with its own draws; the stats pass is untimed (one fixed sun: one pass).",
              "- Wrongly dropped casters: groups dropped that own a texel of the full scene's sun map (reported only).",
              "- Hidden only by another object: groups dropped that own a texel alone but not in the full scene (listed apart).",
              "- The fill check (200 random directions per mesh, seed 169) counts wrongly dropped groups of the stored tables: reported only.",
              ""]
    return lines


def _us(v: Optional[float]) -> str:
    """Nanoseconds to microseconds with one decimal, or a dash."""
    return "-" if v is None else f"{v / 1000:.1f}"


def _conditional_lines(cells: List[Dict[str, Any]]) -> List[str]:
    """The moving-sun results in words (conditional, decides nothing)."""
    out = []
    for name in CFG["conditional_sets"]:
        sub = [c for c in cells if c["set"] == name]
        motion = _motion(name)
        out.append(f"sun turn {motion} deg per frame: " + F.conditional_summary(sub))
        for c in sub:
            out.append(f"{F.cell_wording(c, f'{motion} deg per frame')}: median vs shadow_all {c['median_vs_shadow_all']:.4f}, "
                       f"vs grp_frustum_tuned_md {c['median_vs_grp_frustum_tuned_md']:.4f}")
    return out


def _fmt(v: Optional[float], nd: int = 4) -> str:
    """A ratio with nd decimals, or a dash."""
    return "-" if v is None else f"{v:.{nd}f}"


_FP_CFG = {k: v for k, v in CFG.items() if k != "stage_limits" and not str(k).startswith("_")}

PARAMS = Params(
    common=dict(config=_FP_CFG),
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
