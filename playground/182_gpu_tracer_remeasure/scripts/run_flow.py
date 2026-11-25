"""
Idea 182 (GPU compute-shader tracer for our own BVH trees; the nine ray-tracing tree winners re-measured on the GPU).
MEASUREMENT ONLY (gate option A, confirmed by the owner 2026-11-25): no pass or fail for any winner. The flow's
decision is whether the measurement is usable: VALID (verdict PASS) when the picture checks pass, every timed tree
reproduced its winner's recorded cost, and the A/A control is clean; else INCOMPLETE. The verdict table (holds /
shrinks / gone / reverses / not feasible per winner) is the result.

Stages (the pipeline engine of playground/_shared):

    source     the pins (configs/pins.json): the tool and every recorded input, read, never re-run
    tool       the tool's CPU self-check and its small GPU check (built-in mesh, every layout, both ray sources)
    recipes    per unit (one mesh of one winner family): the trees file, the arms file and the recorded targets
    picture    the plan's checks 1 to 4 on bunny and dragon_res4: picture and test counts against the CPU kernel
    parity     per unit: every tree rebuilt and counted on the winner's recorded views (64 x 64 grids); an arm that
               does not reproduce its record is not timed; the built trees are saved for the timing stage
    estimate   full run: minutes projected from the quick run's rates; refuses a run without one, or far over 3 hours
    timing     per unit: n32 at 1920 x 1080 and 64 x 64, shuffled rounds, A/A control; then the reported layouts
               (n32, n64, wide4) on a few views with their test counts; the thermal cooldown rule between units
    shots      screenshots: every arm on 3 views per mesh class, shaded, with a difference image against the CPU
    score      ratios with ranges, the A/A control, the cost breakdown per arm, the verdict rows
    summary    gate_summary.md and the usability decision (GateSpec: a measurement); a quick run never decides

Every command runs through scripts/timed_run.py: a timeout (about twice its estimate) and a stall check.
"""
from __future__ import annotations

import functools
import json
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
import thermal  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import gate_math as G  # noqa: E402
import pins as P  # noqa: E402
import rebuild_rule as R  # noqa: E402
import report as RP  # noqa: E402
import timed_run  # noqa: E402
import timing_rule as T  # noqa: E402

CFG: Dict[str, Any] = P.load_cfg()
TOOL = fc.REPO / CFG["tool"]
TIMED: Tuple[int, int] = tuple(CFG["sizes"]["timed"])  # type: ignore[assignment]
SMALL: Tuple[int, int] = tuple(CFG["sizes"]["small"])  # type: ignore[assignment]
SHOT: Tuple[int, int] = tuple(CFG["sizes"]["shot"])    # type: ignore[assignment]
AA_RATIO, AA_HALF = float(CFG["aa"]["ratio_max"]), float(CFG["aa"]["half_width_max"])
BOOT_N, BOOT_SEED = int(CFG["bootstrap"]["resamples"]), int(CFG["bootstrap"]["seed"])
ORDER_SEED = int(CFG["timing"]["order_seed"])
BASE, AA = R.BASE_ARM, R.AA_ARM

GATE = (
    "CONFIRMED by the owner 2026-11-25 (option A of the plan, 'measurement only'): no pass or fail for any winner; the "
    "winners' verdicts stay as recorded. The run is VALID when, for every timed mesh, the A/A control (two separate copies "
    "of the default SAH tree, timed in the same shuffled rounds) is within 0.25 % of 1 with a half-width of at most 0.5 %, "
    "no picture check row differs from the CPU tracer, and the default SAH tree reproduced its winner's recorded cost; an "
    "arm whose tree does not reproduce its record is not timed and its row says why. Anything else is INCOMPLETE, as is "
    "another GPU than the RTX 3080 or battery power. The per-winner table (the recorded gain holds, shrinks, is gone or "
    "reverses on the GPU, or is not feasible) is the result and is never a criterion."
)
DECLARED = ("MEASUREMENT ONLY, gate option A confirmed by the owner 2026-11-25 (configs/gate.yaml). PASS here means the "
            "measurement is VALID, never that a tree is faster.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="timed mesh",
    criteria=(Criterion("aa_abs_error", "<=", AA_RATIO), Criterion("aa_half_width", "<=", AA_HALF),
              Criterion("picture_bad_rows", "==", 0), Criterion("baseline_parity_bad", "==", 0)),
    quantifier_phrase="for every timed mesh",
    min_units=1,
    model_scored=False,
    baseline="none: a measurement. The A/A control (two separate copies of the default SAH tree in the same shuffled "
             "rounds) is the noise control; the winners' GPU ratios are reported, never gated",
    min_views_full=int(CFG["views"]["cap"]), min_seeds_full=1,
    notes="a FAIL can only mean the timing of a mesh is not usable; the flow raises INCOMPLETE for that before it "
          "decides. It never says a tree is slower or faster.",
)

_HEAVY = {"seconds": 0.0}


def guarded(fn):
    """A ValueError or KeyError from a rule or a file ends the stage as StepFailed (a verdict, not a traceback)."""
    @functools.wraps(fn)
    def run(ctx: Context):
        try:
            return fn(ctx)
        except (ValueError, KeyError, PermissionError, FileNotFoundError) as e:
            raise fc.StepFailed(f"{fn.__name__}: {e}") from e
    return run


# ---- small helpers ---------------------------------------------------------------------------------------------------

def _abs(rel: Optional[str]) -> Optional[str]:
    return None if not rel else str(fc.REPO / rel)


def _limit(ctx: Context, kind: str, projected_s: float = 0.0) -> float:
    return G.command_timeout_s(projected_s, float(CFG["limits_s"][kind]))


def _stall(ctx: Context) -> float:
    return float(CFG["limits_s"]["stall"][ctx.mode])


def _tool(ctx: Context, args: Sequence[str], log: Path, what: str, kind: str, projected_s: float = 0.0,
          ok_codes: Sequence[int] = (0,)) -> Tuple[int, float]:
    """One tool command with its timeout and stall check. Exit 3 (battery) and 5 (no compute shaders) end INCOMPLETE."""
    t0 = time.perf_counter()
    code = timed_run.run([str(TOOL)] + [str(a) for a in args], log=log, timeout_s=_limit(ctx, kind, projected_s),
                         stall_s=_stall(ctx), what=what, ok_codes=tuple(ok_codes) + (3, 5), cwd=fc.REPO)
    if code == 3:
        raise Incomplete(f"{what}: the tool reports no AC power; plug in and re-run")
    if code == 5:
        raise Incomplete(f"{what}: BLOCKED: the GL context cannot run the compute shader")
    return code, time.perf_counter() - t0


def _scene_args(u: Dict[str, Any]) -> List[str]:
    args: List[str] = []
    if u.get("mesh_path"):
        args += ["--mesh", _abs(u["mesh_path"])]
    if u.get("provenance"):
        args += ["--provenance", _abs(u["provenance"])]
    else:
        args += ["--poses", _abs(u["poses"])]
    return args


def _load_unit(u: Dict[str, Any], cap: int):
    """(trees, arms, targets, groups) of one unit from the winner's record."""
    fam = CFG["families"][u["family"]]
    if u["family"] == "root":
        return R.load_root75(fc.REPO / u["picks"], fc.REPO / u["timing"], cap)
    if u["family"] == "classifier":
        return R.load_cls62(fc.REPO / fam["arms_csv"], fc.REPO / fam["scorer_csv"], cap)
    if u["family"] in ("hybrid61", "hybrid47"):
        return R.load_hyb(fc.REPO / fam["score_dir"], int(fam["seed"]), cap, fam["stems"])
    if u["family"] == "structure":
        return R.load_struct14(fc.REPO / fam["sidecar"], fc.REPO / fam["schema_py"], cap)
    raise ValueError(f"unknown family {u['family']}")


def _jitters(u: Dict[str, Any]) -> List[int]:
    return [int(j) for j in CFG["families"][u["family"]].get("jitters", [0])]


def _views_of(arms_csv: Path) -> List[int]:
    seen: List[int] = []
    for line in Path(arms_csv).read_text(encoding="utf-8").splitlines()[1:]:
        v = int(line.split(",")[0])
        if not seen or seen[-1] != v:
            seen.append(v)
    return seen


def _subset_arms(arms_csv: Path, views: Sequence[int], out: Path) -> Path:
    keep = {int(v) for v in views}
    lines = Path(arms_csv).read_text(encoding="utf-8").splitlines()
    out.write_text("\n".join([lines[0]] + [ln for ln in lines[1:] if int(ln.split(",")[0]) in keep]) + "\n", encoding="utf-8")
    return out


def _cooldown(ctx: Context, where: str) -> None:
    """The owner's thermal rule: after about 2 hours of heavy GPU work, 50 minutes idle before the next heavy job;
    skipped (or cut short) when the GPU reads below 47 C. The temperature is read only here, between commands."""
    cd = CFG["cooldown"]
    thermal.between(where)  # the shared guard (a no-op unless NOSP_THERMAL_GUARD=1)
    if not G.cooldown_due(_HEAVY["seconds"], float(cd["heavy_s"])):
        return
    log = ctx.stage_dir / "cooldown.jsonl"
    start = time.time()
    until = datetime.now() + timedelta(seconds=float(cd["idle_s"]))
    print(f"  cooldown before {where}: {_HEAVY['seconds'] / 60.0:.0f} min of heavy GPU work; idle until {until:%H:%M} "
          f"(skipped below {cd['skip_below_c']} C)", flush=True)
    why = "idle time over"
    while True:
        reading = thermal.read_gpu()
        temp = None if reading is None else reading.get("temp_c")
        waited = time.time() - start
        if G.cooldown_done(waited, None if temp is None else float(temp), float(cd["idle_s"]), float(cd["skip_below_c"])):
            if waited < float(cd["idle_s"]):
                why = f"cut short: the GPU reads {temp} C"
            break
        print(f"  ... cooldown: {waited / 60.0:.0f} min idle, GPU {temp} C", flush=True)
        time.sleep(float(cd["poll_s"]))
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"where": where, "heavy_s": _HEAVY["seconds"], "waited_s": time.time() - start, "end": why}) + "\n")
    print(f"  cooldown done ({why})", flush=True)
    _HEAVY["seconds"] = 0.0


# ---- stages ----------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        units = P.units(CFG, ctx.mode)
        wanted = [CFG["tool"]]
        for case in CFG["check_cases"].values():
            if isinstance(case, dict):
                wanted += [p for p in (case.get("mesh"), case.get("poses")) if p]
        if ctx.mode == "full":
            wanted = P.pinned_paths(CFG)
        else:
            for u in units:
                wanted += [p for p in (u.get("mesh_path"), u.get("poses"), u.get("provenance"), u.get("picks"), u.get("timing")) if p]
        bad = P.problems(CFG, only=list(dict.fromkeys(wanted)))
        unpinned = [b for b in bad if b.startswith("not pinned yet")]
        if unpinned:
            raise Incomplete("pins missing: " + "; ".join(unpinned[:4]))
        if bad:
            raise fc.StepFailed("pinned inputs: " + "; ".join(bad[:6]))
        if ctx.mode == "full":
            wrong = P.mesh_problems(CFG)
            if wrong:
                raise fc.StepFailed("; ".join(wrong[:4]))
        print(f"  {len(units)} units, {len(wanted)} pinned files checked")
        return {"units": units}
    return Stage("source", guarded(fn), "the pins: the tool and every recorded input (read, never re-run)")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        _tool(ctx, ["--self-check"], ctx.stage_dir / "self_check.log", "tool self-check", "self_check")
        _tool(ctx, ["--gl-check", "--out", ctx.stage_dir / "glcheck"], ctx.stage_dir / "gl_check.log", "tool GPU check", "gl_check")
        text = (ctx.stage_dir / "gl_check.log").read_text(encoding="utf-8", errors="replace")
        renderer = next((ln.split("renderer:", 1)[1].strip() for ln in text.splitlines() if "renderer:" in ln), "")
        if CFG["renderer_must_contain"] not in renderer:
            raise Incomplete(f"renderer is {renderer!r}; the GPU must be the {CFG['renderer_must_contain']}")
        pngs = sorted(str(p) for p in ctx.stage_dir.glob("glcheck_*.png"))
        if not pngs:
            raise fc.StepFailed("the tool's GPU check wrote no screenshot")
        return {"renderer": renderer, "glcheck_pngs": pngs}
    return Stage("tool", guarded(fn), "the tool's CPU self-check and its small GPU check, with screenshots")


def recipes_stage() -> Stage:
    def fn(ctx: Context):
        cap = int(ctx.p["views"])
        out: Dict[str, Any] = {}
        for u in ctx.out["units"]:
            trees, arms, targets, groups = _load_unit(u, cap)
            d = ctx.stage_dir / u["family"] / u["mesh"]
            tp, ap = R.write_unit(d, trees, arms)
            (d / "targets.json").write_text(json.dumps([[v, a, j, kind, val] for (v, a, j), (kind, val) in sorted(targets.items())]),
                                            encoding="utf-8")
            (d / "groups.json").write_text(json.dumps({str(v): int(g) for v, g in groups.items()}), encoding="utf-8")
            out[u["name"]] = {"dir": str(d), "trees": str(tp), "arms": str(ap), "views": len(groups), "tree_count": len(trees),
                              "arm_names": sorted({a for _, a, _, _ in arms})}
            print(f"  {u['name']}: {len(groups)} views, {len(trees)} trees, arms {out[u['name']]['arm_names']}")
        return {"recipes": out}
    return Stage("recipes", guarded(fn), "per unit: the trees file, the arms file and the recorded targets")


def picture_stage() -> Stage:
    def fn(ctx: Context):
        n = int(CFG["views"]["check"])
        layouts = ",".join(CFG["layouts"]["reported"])
        sizes = f"{TIMED[0]}x{TIMED[1]},{SMALL[0]}x{SMALL[1]}"
        out: Dict[str, Any] = {}
        bad_rows = 0
        ties = 0
        for name, case in CFG["check_cases"].items():
            if not isinstance(case, dict):
                continue
            d = ctx.stage_dir / name
            poses = fc.REPO / case["poses"]
            total = sum(1 for ln in poses.read_text(encoding="utf-8").splitlines() if ln and ln[0].isdigit())
            views = [int(v) for v in np.floor(np.arange(n) * (total / n))]
            trees, arms = R.check_case(views)
            tp, ap = R.write_unit(d, trees, arms)
            scene = (["--mesh", _abs(case["mesh"])] if case.get("mesh") else []) + ["--poses", str(poses)]
            common = scene + ["--trees", tp, "--arms", ap, "--layouts", layouts]
            _tool(ctx, ["--mode", "count"] + common + ["--grid", CFG["grid"], "--out", d / "check"], d / "count.log",
                  f"{name}: picture and counts on the 64 x 64 grid", "count")
            _tool(ctx, ["--mode", "verify"] + common + ["--sizes", sizes, "--out", d / "check"], d / "verify.log",
                  f"{name}: picture at the timed sizes", "verify")
            crows, vrows = R.read_counts(d / "check_count.csv"), R.read_counts(d / "check_verify.csv")
            case_bad = 0
            for r in crows:
                same = int(r["t_diff_px"]) == 0 and int(r["id_diff_px"]) == int(r["tie_px"]) and int(r["count_diff_px"]) == 0
                n32 = r["layout"] != "n32" or (r["gpu_box"] == r["cpu_box"] and r["gpu_tri"] == r["cpu_tri"])
                same_gpu = r["gpu_box"] == r["mirror_box"] and r["gpu_tri"] == r["mirror_tri"]
                case_bad += 0 if (same and n32 and same_gpu and int(r["hit_px"]) > 0) else 1
                ties += int(r["tie_px"])
            for r in vrows:
                same = int(r["t_diff_px"]) == 0 and int(r["id_diff_px"]) == int(r["tie_px"]) and int(r["timed_diff_px"]) == 0
                case_bad += 0 if (same and int(r["hit_px"]) > 0) else 1
                ties += int(r["tie_px"])
            bad_rows += case_bad
            out[name] = {"views": views, "count_rows": len(crows), "verify_rows": len(vrows), "bad_rows": case_bad,
                         "count_csv": str(d / "check_count.csv"), "verify_csv": str(d / "check_verify.csv"),
                         "ties_csv": str(d / "check_verify_ties.csv")}
            print(f"  {name}: {len(crows)} grid rows and {len(vrows)} picture rows checked, {case_bad} differ from the CPU")
        if bad_rows:
            raise Incomplete(f"the GPU picture or its test counts differ from the CPU tracer in {bad_rows} rows (beyond listed "
                             "ties): fix before anything else (the plan's first stop)")
        return {"picture": {"cases": out, "bad_rows": bad_rows, "tie_px": ties}}
    return Stage("picture", guarded(fn), "checks 1 to 4 on bunny and dragon_res4: picture and counts equal the CPU kernel's")


def parity_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        tol = float(CFG["parity_tolerance"])
        seconds = 0.0
        for u in ctx.out["units"]:
            rec = ctx.out["recipes"][u["name"]]
            d = ctx.stage_dir / u["family"] / u["mesh"]
            saved = d / "trees"
            if saved.is_dir():
                shutil.rmtree(saved)
            saved.mkdir(parents=True)
            _cooldown(ctx, f"parity of {u['name']}")
            _, sec = _tool(ctx, ["--mode", "count"] + _scene_args(u) +
                           ["--trees", rec["trees"], "--arms", rec["arms"], "--layouts", "n32", "--grid", CFG["grid"],
                            "--jitters", ",".join(str(j) for j in _jitters(u)), "--save-trees", saved, "--pool-mb", CFG["pool_mb"],
                            "--out", d / "parity"], d / "parity.log", f"{u['name']}: rebuild and count on the recorded views", "count",
                           projected_s=float(ctx.out.get("projection", {}).get(u["name"], {}).get("parity_s", 0.0)))
            seconds += sec
            _HEAVY["seconds"] += sec
            rows = R.read_counts(d / "parity_count.csv")
            targets = {(int(v), a, int(j)): (kind, tuple(val) if isinstance(val, list) else val)
                       for v, a, j, kind, val in json.loads((Path(rec["dir"]) / "targets.json").read_text(encoding="utf-8"))}
            par = R.parity(rows, targets, tol)
            gpu_bad = sum(1 for r in rows if int(r["t_diff_px"]) or int(r["id_diff_px"]) != int(r["tie_px"]) or int(r["count_diff_px"])
                          or r["gpu_box"] != r["cpu_box"] or r["gpu_tri"] != r["cpu_tri"])
            failed = sorted(a for a, s in par.items() if not s["ok"])
            unjudged = sorted(set(rec["arm_names"]) - set(par))
            base_ok = BASE in par and par[BASE]["ok"] and AA in par and par[AA]["ok"]
            arms_rows = [tuple(ln.split(",")) for ln in Path(rec["arms"]).read_text(encoding="utf-8").splitlines()[1:]]
            kept = R.drop_arms([(int(v), a, t, f) for v, a, t, f in arms_rows], failed + unjudged)
            timed_arms = d / "arms_timed.csv"
            timed_arms.write_text("view,arm,tree,fallback\n" + "".join(f"{v},{a},{t},{f}\n" for v, a, t, f in kept), encoding="utf-8")
            # The timing stage loads the trees built here instead of building them again.
            lines = Path(rec["trees"]).read_text(encoding="utf-8").splitlines()
            timed_trees = d / "trees_timed.csv"
            body = []
            for ln in lines[1:]:
                tid = ln.split(",")[0]
                path = saved / f"{tid}.x182tree"
                body.append(f"{tid},file,{path}" if path.is_file() else ln)
            timed_trees.write_text("\n".join([lines[0]] + body) + "\n", encoding="utf-8")
            out[u["name"]] = {"dir": str(d), "count_csv": str(d / "parity_count.csv"), "trees_csv": str(d / "parity_trees.csv"),
                              "saved_trees": str(saved), "recipe_trees": rec["trees"], "arms_timed": str(timed_arms),
                              "trees_timed": str(timed_trees), "parity": par, "failed_arms": failed, "unjudged_arms": unjudged,
                              "baseline_ok": bool(base_ok), "gpu_bad_rows": gpu_bad, "seconds": sec,
                              "timed_arm_names": sorted({a for _, a, _, _ in kept})}
            print(f"  {u['name']}: parity " + ", ".join(f"{a} {'ok' if s['ok'] else 'FAILED'}" for a, s in sorted(par.items()))
                  + (f"; not judged (no record): {unjudged}" if unjudged else "") + f"; {gpu_bad} GPU rows differ from the CPU")
        root_bad = [n for n, o in out.items() if n.startswith("root/") and (not o["baseline_ok"] or "pick" in o["failed_arms"])]
        if root_bad:
            raise Incomplete(f"winner 75's rebuilt trees do not reproduce the recorded costs on {root_bad[:4]}: the main "
                             "comparison has no basis (the plan's third stop)")
        return {"parity": out, "parity_seconds": seconds}
    return Stage("parity", guarded(fn), "every tree rebuilt and counted on the recorded views; a tree that fails is not timed")


def _frames_per_view(arms: int, layouts: int, sizes: int, rounds: int) -> int:
    return arms * layouts * sizes * rounds


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        if ctx.mode == "quick":
            print("  quick run: the full-run estimate is written by the score stage from this run's measured rates")
            return {"projection": {}, "estimate": {"mode": "quick"}}
        qfile = fc.output_root(IDEA, "quick") / "full_run_estimate.json"
        if not qfile.is_file():
            raise Incomplete("the full run's estimate needs a completed quick run: none found; run the quick run first")
        q = json.loads(qfile.read_text(encoding="utf-8"))
        est = CFG["estimate"]
        minutes = float(q["full_minutes"])
        if minutes > float(est["limit_minutes"]) * float(est["stop_factor"]):
            raise Incomplete(f"FULL RUN ESTIMATED {minutes:.0f} MIN, far over the {est['limit_minutes']} MIN limit: wait for the owner")
        rounds = int(ctx.p["warmup"]) + int(ctx.p["repeats"])
        proj: Dict[str, Any] = {}
        for u in ctx.out["units"]:
            rec = ctx.out["recipes"][u["name"]]
            frames = rec["views"] * _frames_per_view(len(rec["arm_names"]), 1, 2, rounds)
            tri = float(u.get("triangles") or 4968)
            proj[u["name"]] = {"time_s": frames * float(q["sec_per_frame"]),
                               "parity_s": rec["tree_count"] * tri * float(q["sec_per_tree_triangle"])}
        print(f"  ESTIMATE FOR THIS FULL RUN: about {minutes:.0f} minutes (from the quick run's rates; cooldowns not included)")
        (ctx.stage_dir / "estimate.json").write_text(json.dumps({"from": str(qfile), **q}, indent=1), encoding="utf-8")
        return {"projection": proj, "estimate": q}
    return Stage("estimate", guarded(fn), "full-run minutes from the quick run's rates; far over 3 hours stops loudly")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        sizes = f"{TIMED[0]}x{TIMED[1]},{SMALL[0]}x{SMALL[1]}"
        reported = ",".join(CFG["layouts"]["reported"])
        tm = CFG["timing"]
        seconds = 0.0
        for u in ctx.out["units"]:
            par = ctx.out["parity"][u["name"]]
            if not par["baseline_ok"]:
                out[u["name"]] = {"timed": False, "why": "the default SAH tree did not reproduce its recorded cost"}
                continue
            d = ctx.stage_dir / u["family"] / u["mesh"]
            d.mkdir(parents=True, exist_ok=True)
            have_saved = all(Path(ln.split(",", 2)[2]).is_file() for ln in Path(par["trees_timed"]).read_text(encoding="utf-8").splitlines()[1:]
                             if ln.split(",")[1] == "file")
            trees = par["trees_timed"] if have_saved else par["recipe_trees"]
            common = _scene_args(u) + ["--trees", trees, "--pool-mb", CFG["pool_mb"]]
            _cooldown(ctx, f"timing of {u['name']}")
            proj = float(ctx.out.get("projection", {}).get(u["name"], {}).get("time_s", 0.0))
            _, sec = _tool(ctx, ["--mode", "time"] + common +
                           ["--arms", par["arms_timed"], "--layouts", ",".join(CFG["layouts"]["timed"]), "--sizes", sizes,
                            "--warmup", ctx.p["warmup"], "--repeats", ctx.p["repeats"], "--order-seed", ORDER_SEED,
                            "--stream", tm["stream"], "--out", d / "main"], d / "time.log", f"{u['name']}: timing", "time",
                           projected_s=proj)
            # The reported layouts on a few views, with their test counts.
            views = R.pick_views(_views_of(Path(par["arms_timed"])), int(ctx.p["layout_views"]))
            sub = _subset_arms(Path(par["arms_timed"]), views, d / "arms_layouts.csv")
            _, sec2 = _tool(ctx, ["--mode", "time"] + common +
                            ["--arms", sub, "--layouts", reported, "--sizes", f"{TIMED[0]}x{TIMED[1]}", "--warmup", ctx.p["warmup"],
                             "--repeats", ctx.p["repeats"], "--order-seed", ORDER_SEED + 1, "--stream", tm["stream"],
                             "--out", d / "layouts"], d / "layouts.log", f"{u['name']}: reported layouts", "time", projected_s=proj)
            _, sec3 = _tool(ctx, ["--mode", "count"] + common + ["--arms", sub, "--layouts", reported, "--grid", CFG["grid"],
                                                               "--out", d / "layouts"], d / "layouts_count.log",
                            f"{u['name']}: test counts of the reported layouts", "count")
            seconds += sec + sec2
            _HEAVY["seconds"] += sec + sec2 + sec3
            for name, seed in (("main", ORDER_SEED), ("layouts", ORDER_SEED + 1)):
                probs = T.header_problems(T.read_header(d / f"{name}_time.csv"), seed, CFG["renderer_must_contain"])
                if probs:
                    raise Incomplete(f"{u['name']}: the timing is not usable: " + "; ".join(probs))
            shutil.rmtree(par["saved_trees"], ignore_errors=True)  # the saved trees are large and no longer needed
            head = T.read_header(d / "main_time.csv")
            out[u["name"]] = {"timed": True, "dir": str(d), "seconds": sec, "layout_seconds": sec2, "layout_views": views,
                              "timed_frames": int(head.get("timed_frames", "0")), "renderer": head.get("renderer", "")}
        return {"timing": out, "timing_seconds": seconds}
    return Stage("timing", guarded(fn), "n32 at 1920 x 1080 and 64 x 64 with the A/A control; then n64 and wide4 on a few views")


def shots_stage() -> Stage:
    def fn(ctx: Context):
        n = int(CFG["views"]["shots"])
        first: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for u in ctx.out["units"]:
            if ctx.out["timing"][u["name"]].get("timed"):
                first.setdefault((u["family"], u.get("category", "")), u)
        images: List[Dict[str, Any]] = []
        for (fam, cat), u in sorted(first.items()):
            par = ctx.out["parity"][u["name"]]
            d = ctx.stage_dir / fam / u["mesh"]
            d.mkdir(parents=True, exist_ok=True)
            views = R.pick_views(_views_of(Path(par["arms_timed"])), n)
            sub = _subset_arms(Path(par["arms_timed"]), views, d / "arms_shots.csv")
            _cooldown(ctx, f"screenshots of {u['name']}")
            _tool(ctx, ["--mode", "shot"] + _scene_args(u) +
                  ["--trees", par["recipe_trees"], "--arms", sub, "--layouts", ",".join(CFG["layouts"]["reported"]),
                   "--sizes", f"{SHOT[0]}x{SHOT[1]}", "--pool-mb", CFG["pool_mb"], "--out", d / "shot"], d / "shot.log",
                  f"{u['name']}: screenshots", "shot")
            for r in R.read_counts(d / "shot_shot.csv"):
                if not Path(r["file"]).is_file() or not Path(r["diff_file"]).is_file():
                    raise fc.StepFailed(f"screenshot missing: {r['file']}")
                if int(r["hit_px"]) <= 0:
                    raise fc.StepFailed(f"screenshot is empty (nothing hit): {r['file']}")
                images.append({"family": fam, "class": cat, "mesh": u["mesh"], "view": int(r["view"]), "arm": r["arm"],
                               "layout": r["layout"], "file": r["file"], "diff_file": r["diff_file"], "hit_px": int(r["hit_px"]),
                               "differs_from_cpu_px": int(r["t_diff_px"]), "tie_px": int(r["tie_px"])})
            for arm in par["timed_arm_names"]:
                if not any(i["mesh"] == u["mesh"] and i["family"] == fam and i["arm"] == arm for i in images):
                    raise fc.StepFailed(f"{u['name']}: no screenshot of arm {arm}")
        (ctx.stage_dir / "screenshots.json").write_text(json.dumps(images, indent=1), encoding="utf-8")
        bad = sum(1 for i in images if i["differs_from_cpu_px"])
        print(f"  {len(images)} screenshots (each with a difference image) under {ctx.stage_dir}; {bad} differ from the CPU "
              "picture; read them before accepting the run")
        return {"screenshots": {"count": len(images), "index": str(ctx.stage_dir / "screenshots.json"), "differ": bad}}
    return Stage("shots", guarded(fn), "every arm on 3 views per mesh class, shaded, with a difference image against the CPU")


def _recorded_cost_ratio(targets, views: Sequence[int], arm: str, base: str, jitters: Sequence[int], ct: float = 1.0,
                         ci: float = 1.2) -> Optional[float]:
    def cost(key):
        kind, val = targets[key]
        return float(val) if kind == "cost" else ct * float(val[0]) + ci * float(val[1])
    try:
        num = sum(cost((int(v), arm, int(j))) for v in views for j in jitters)
        den = sum(cost((int(v), base, int(j))) for v in views for j in jitters)
    except KeyError:
        return None
    return num / den if den > 0 else None


def _score_unit(ctx: Context, u: Dict[str, Any]) -> Dict[str, Any]:
    fam = CFG["families"][u["family"]]
    rec, par, tim = ctx.out["recipes"][u["name"]], ctx.out["parity"][u["name"]], ctx.out["timing"][u["name"]]
    if not tim.get("timed"):
        return {"timed": False, "why": tim.get("why", "")}
    d = Path(tim["dir"])
    rows = T.read_time(d / "main_time.csv")
    samples = T.read_samples(d / "main_samples.csv")
    views = _views_of(Path(par["arms_timed"]))
    groups_of = {int(v): int(g) for v, g in json.loads((Path(rec["dir"]) / "groups.json").read_text(encoding="utf-8")).items()}
    groups = [groups_of[v] for v in views]
    targets = {(int(v), a, int(j)): (kind, val) for v, a, j, kind, val in
               json.loads((Path(rec["dir"]) / "targets.json").read_text(encoding="utf-8"))}
    arms = par["timed_arm_names"]
    big = T.by_arm(rows, views, arms, "n32", TIMED)
    small = T.by_arm(rows, views, arms, "n32", SMALL)
    aa = T.aa_check(big[BASE], big[AA], groups, BOOT_N, BOOT_SEED, AA_RATIO, AA_HALF)
    pairs: List[Tuple[str, str]] = [(a, b) for a, b in fam["arms"].items()] + [tuple(p) for p in fam.get("extra_ratios", [])]
    # Winner 14: the per-view cheapest binary entrant by its RECORDED count (the pick is replayed, not re-decided).
    if u["family"] == "structure":
        names = [a for a in ("sah", "bvh_index", "tinybvh") if a in arms]
        cost = np.array([[1.0 * targets[(v, a, 0)][1][0] + 1.2 * targets[(v, a, 0)][1][1] for a in names] for v in views])
        choice = np.argmin(cost, axis=1)
        for table in (big, small):
            table["pick14"] = np.array([table[names[c]][i] for i, c in enumerate(choice)])
        pairs.append(("pick14", "sah"))
        rec_pick = float(cost[np.arange(len(views)), choice].sum() / cost[:, names.index("sah")].sum())
    ratios = []
    for arm, base in pairs:
        if arm not in big or base not in big:
            ratios.append({"arm": arm, "base": base, "ratio": float("nan"), "lower": float("nan"), "upper": float("nan"),
                           "label": "not feasible", "why": "the arm's tree did not reproduce its recorded cost"})
            continue
        ci = T.ratio_ci(big[arm], big[base], groups, BOOT_N, BOOT_SEED)
        recorded = rec_pick if arm == "pick14" else _recorded_cost_ratio(targets, views, arm, base, [0])
        row = {"arm": arm, "base": base, **ci, "ratio_small": T.pooled_ratio(small[arm], small[base]),
               "recorded_cost_ratio": recorded, "label": G.verdict_label(ci["lower"], ci["upper"], ci["ratio"], recorded)}
        if u["family"] == "classifier":
            row["recorded_cost_ratio_jitters_1_4"] = _recorded_cost_ratio(targets, views, arm, base, [1, 2, 3, 4])
        ratios.append(row)
    count_rows = R.read_counts(Path(par["count_csv"]))
    trees = R.read_counts(d / "main_trees.csv")
    brk = [RP.breakdown(a, "n32", TIMED, rows, samples, trees, count_rows) for a in arms]
    lrows = T.read_time(d / "layouts_time.csv")
    lsamples = T.read_samples(d / "layouts_samples.csv")
    ltrees = R.read_counts(d / "layouts_trees.csv")
    lcount = R.read_counts(d / "layouts_count.csv")
    lviews = [int(v) for v in tim["layout_views"]]
    layouts = []
    for layout in CFG["layouts"]["reported"]:
        tab = T.by_arm(lrows, lviews, arms, layout, TIMED)
        n32 = T.by_arm(lrows, lviews, arms, "n32", TIMED)
        for a in arms:
            layouts.append({"arm": a, "layout": layout, "median_us": float(np.median(tab[a])) / 1e3,
                            "vs_n32": T.pooled_ratio(tab[a], n32[a]), "vs_base_same_layout": T.pooled_ratio(tab[a], tab[BASE])})
            if layout != "n32":
                brk.append(RP.breakdown(a, layout, TIMED, lrows, lsamples, ltrees, lcount))
    return {"timed": True, "views": len(views), "aa": aa, "ratios": ratios, "breakdown": brk, "layouts": layouts,
            "gate_row": G.gate_row(u["name"], aa, par["gpu_bad_rows"], 0 if par["baseline_ok"] else 1),
            "failed_arms": par["failed_arms"], "unjudged_arms": par["unjudged_arms"]}


def _winner_rows(ctx: Context, scores: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    fams = CFG["families"]

    def mesh_ratios(family: str, arm: str, base: str, recorded_key: Optional[str] = None, recorded_by_mesh=None):
        out = []
        for u in ctx.out["units"]:
            s = scores.get(u["name"])
            if u["family"] != family or not s or not s.get("timed"):
                continue
            for r in s["ratios"]:
                if r["arm"] == arm and r["base"] == base and np.isfinite(r["ratio"]):
                    recorded = recorded_by_mesh.get(u["mesh"]) if recorded_by_mesh is not None else r.get(recorded_key or "recorded_cost_ratio")
                    out.append({"mesh": u["mesh"], "ratio": r["ratio"], "lower": r["lower"], "upper": r["upper"], "recorded": recorded})
        return out

    def add(winner: str, family: str, arm: str, base: str, what: str, recorded_what: str, recorded_key=None, recorded_by_mesh=None):
        mr = mesh_ratios(family, arm, base, recorded_key, recorded_by_mesh)
        recs = [m["recorded"] for m in mr if m["recorded"] is not None]
        rows.append(RP.winner_row(winner, what, float(np.median(recs)) if recs else None, recorded_what, mr, BOOT_N, BOOT_SEED))

    if ctx.mode == "full":
        r81 = R.recorded_81(fc.REPO / fams["root"]["record"] / "04_score" / "scores.json")
        add("75", "root", "pick", "sah", "picked root-split tree / default SAH", "counted cost", recorded_by_mesh={m: v["cost_ratio"] for m, v in r81.items()})
        add("81", "root", "pick", "sah", "picked root-split tree / default SAH", "CPU time", recorded_by_mesh={m: v["time_ratio"] for m, v in r81.items()})
    else:
        add("75 (quick: idea 80's meshes)", "root", "pick", "sah", "picked root-split tree / default SAH", "counted cost")
    add("56", "classifier", "classifier", "sah", "classifier's root plane / default SAH", "counted cost")
    add("62", "classifier", "classifier", "sah", "classifier's root plane / default SAH", "counted cost, re-jittered rays",
        recorded_key="recorded_cost_ratio_jitters_1_4")
    for w, f in (("47", "hybrid47"), ("61", "hybrid61")):
        add(f"{w} (H1 / heuristic)", f, "h1", "heuristic", "H1 / heuristic, SAH below both", "counted cost")
        add(f"{w} (H1 / H0)", f, "h1", "h0", "H1 / H0, SAH below both", "counted cost")
    add("14", "structure", "pick14", "sah", "cheapest binary entrant per view / flatbvh-sah", "counted cost")
    return rows


def score_stage() -> Stage:
    def fn(ctx: Context):
        scores: Dict[str, Any] = {}
        for u in ctx.out["units"]:
            scores[u["name"]] = _score_unit(ctx, u)
            s = scores[u["name"]]
            if s.get("timed"):
                gated = next((r for r in s["ratios"] if np.isfinite(r["ratio"])), None)
                print(f"  {u['name']}: A/A {s['aa']['ratio']:.5f} ({'clean' if s['aa']['ok'] else 'NOT clean'})"
                      + (f"; {gated['arm']}/{gated['base']} {gated['ratio']:.4f} [{gated['lower']:.4f}, {gated['upper']:.4f}] {gated['label']}" if gated else ""))
        winners = _winner_rows(ctx, scores)
        result: Dict[str, Any] = {"units": scores, "winners": winners}
        if ctx.mode == "quick":
            # The quick run's rates and the full-run estimate (written whenever the timing stage finished).
            rounds_q = int(ctx.p["warmup"]) + int(ctx.p["repeats"])
            frames_q = sum(ctx.out["recipes"][u["name"]]["views"] * _frames_per_view(len(ctx.out["parity"][u["name"]]["timed_arm_names"]), 1, 2, rounds_q)
                           for u in ctx.out["units"] if ctx.out["timing"][u["name"]].get("timed"))
            time_s = sum(t.get("seconds", 0.0) for t in ctx.out["timing"].values())
            tri_q = {"bunny": 4968.0, "dragon_res4": 11102.0}
            tt_q = sum(ctx.out["recipes"][u["name"]]["tree_count"] * tri_q.get(u["mesh"], 4968.0) for u in ctx.out["units"])
            spf = time_s / max(frames_q, 1)
            sptt = float(ctx.out["parity_seconds"]) / max(tt_q, 1.0)
            cap, rounds_f = int(CFG["views"]["cap"]), int(CFG["timing"]["warmup"]) + int(CFG["timing"]["repeats"])
            frames_f, tt_f = 0.0, 0.0
            for fu in P.units(CFG, "full"):
                trees, arms, _, groups = _load_unit(fu, cap)
                n_arms = len({a for _, a, _, _ in arms})
                frames_f += len(groups) * _frames_per_view(n_arms, 1, 2, rounds_f)
                frames_f += min(len(groups), int(CFG["views"]["layouts"])) * _frames_per_view(n_arms, len(CFG["layouts"]["reported"]), 1, rounds_f)
                tt_f += len(trees) * float(fu.get("triangles") or 4968)
            minutes = G.estimate_minutes(frames_f, spf, tt_f, sptt, float(CFG["estimate"]["fixed_s"]))
            est = {"sec_per_frame": spf, "sec_per_tree_triangle": sptt, "full_frames": frames_f, "full_tree_triangles": tt_f,
                   "full_minutes": minutes, "limit_minutes": CFG["estimate"]["limit_minutes"],
                   "note": "frames at the quick run's seconds per timed frame (everything a timing command does), trees at its "
                           "seconds per tree and triangle of CPU rebuilding; cooldowns are not in this number"}
            (fc.output_root(IDEA, "quick") / "full_run_estimate.json").write_text(json.dumps(est, indent=1), encoding="utf-8")
            print(f"  ESTIMATE FOR THE FULL RUN: about {minutes:.0f} minutes (limit {CFG['estimate']['limit_minutes']})")
            result["full_run_estimate"] = est
        (ctx.stage_dir / "scores.json").write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
        return {"scores_file": str(ctx.stage_dir / "scores.json")}
    return Stage("score", guarded(fn), "ratios with ranges, the A/A control, the cost breakdown per arm, the verdict rows")


def summary_lines(ctx: Context, result: Dict[str, Any]) -> List[str]:
    units, winners = result["units"], result["winners"]
    pic, shots = ctx.out["picture"], ctx.out["screenshots"]
    L = [f"# {IDEA.name} - measurement summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED, "",
         f"GPU: {ctx.out['renderer']}. Timer: one GL_TIME_ELAPSED query around one dispatch; glFinish before each query; "
         "no read-back, barrier or sync inside a timed frame. Statistic: per view the median of the timed rounds; a mesh's "
         "ratio is the sum of its views' medians over the baseline's; ranges are 95 % bootstraps over whole directions.", "",
         f"Picture checks (bunny, dragon_res4; 3 trees; every layout; 64 x 64 grid and the timed sizes): "
         f"{pic['bad_rows']} rows differ from the CPU tracer; {pic['tie_px']} tie pixels (two triangles at the same distance) listed.", ""]
    L += RP.verdict_table(winners, {"09": R.NOT_FEASIBLE["09"], "59": R.NOT_FEASIBLE["59"],
                                    "14 (oracle entrant)": R.NOT_FEASIBLE["14_oracle"], "14 (other entrants)": R.NOT_FEASIBLE["14_other"]})
    by_family: Dict[str, List[Dict[str, Any]]] = {}
    for u in ctx.out["units"]:
        s = units[u["name"]]
        if not s.get("timed"):
            by_family.setdefault(u["family"], []).append({"mesh": u["mesh"], "arm": "-", "base": "-", "ratio": None, "lower": None,
                                                           "upper": None, "label": f"not timed: {s.get('why', '')}", "aa_ratio": None})
            continue
        for r in s["ratios"]:
            by_family.setdefault(u["family"], []).append({"mesh": u["mesh"], "arm": r["arm"], "base": r["base"],
                                                           "recorded": r.get("recorded_cost_ratio"), "ratio": r["ratio"],
                                                           "lower": r["lower"], "upper": r["upper"], "ratio_small": r.get("ratio_small"),
                                                           "label": r["label"] + (f" ({r['why']})" if r.get("why") else ""),
                                                           "aa_ratio": s["aa"]["ratio"]})
    for fam, rows in by_family.items():
        L += RP.unit_table(f"Family {fam} (winners {', '.join(CFG['families'][fam]['winners'])}): {CFG['families'][fam]['what']}", rows)
    for u in ctx.out["units"]:
        s = units[u["name"]]
        if s.get("timed") and (ctx.mode == "quick" or u["family"] != "root" or u.get("category") in ("test-mesh",)):
            L += RP.breakdown_table(u["name"], s["breakdown"])
    L += ["Cost breakdowns of the other meshes are in the score stage's scores.json (every unit, every arm).", "",
          "## Reported layouts (n64, wide4): never part of a verdict", "",
          "| unit | arm | layout | median frame, us | against n32 | against the default SAH tree in the same layout |", "|---|---|---|---:|---:|---:|"]
    for u in ctx.out["units"]:
        s = units[u["name"]]
        for r in (s.get("layouts") or []):
            L.append(f"| {u['name']} | {r['arm']} | {r['layout']} | {RP.fmt(r['median_us'])} | {RP.fmt(r['vs_n32'], 4)} | {RP.fmt(r['vs_base_same_layout'], 4)} |")
    L += ["", "Not measured here: build time (no gate claims it) and the cost of building every candidate tree per mesh. "
          "All picked trees of a batch stay resident in one buffer; a tree switch is one uniform.",
          f"Screenshots: {shots['count']} images with difference images, listed in {shots['index']}; {shots['differ']} differ from "
          "the CPU picture. Read them before accepting the run."]
    return L


def summary_stage() -> Stage:
    def fn(ctx: Context):
        result = json.loads(Path(ctx.out["scores_file"]).read_text(encoding="utf-8"))
        report = ctx.stage_dir / "gate_summary.md"
        lines = summary_lines(ctx, result)
        if ctx.mode == "quick" and "full_run_estimate" in result:
            lines += ["", f"Full-run estimate from this quick run: about {result['full_run_estimate']['full_minutes']:.0f} minutes."]
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines[:12]))
        if ctx.mode == "quick":
            raise Incomplete("quick run: no decision (wiring, the picture checks and the full-run estimate; never a verdict)")
        units = result["units"]
        timed = {n: s for n, s in units.items() if s.get("timed")}
        aa_bad = [p for p in (T.aa_problem(n, s["aa"], AA_RATIO, AA_HALF) for n, s in sorted(timed.items())) if p]
        base_bad = [n for n, s in sorted(units.items()) if not s.get("timed")]
        v = G.validity(int(ctx.out["picture"]["bad_rows"]) + sum(s["gate_row"]["picture_bad_rows"] for s in timed.values()),
                       base_bad, aa_bad, [], len(timed))
        if not v["valid"]:
            raise Incomplete("the measurement is not VALID: " + "; ".join(v["reasons"][:6]))
        res = GATE_SPEC.evaluate([s["gate_row"] for _, s in sorted(timed.items())], expected=len(ctx.out["units"]))
        for r in result["winners"]:
            if r["ratio"] is not None:
                ctx.metrics[f"gpu_ratio_{r['winner'].split(' ')[0]}_{r['what'].split(' ')[0]}"] = round(float(r["ratio"]), 5)
        return Context.decide_gate(res, report=str(report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the usability decision (a measurement); quick never decides")


STAGES = [source_stage(), tool_stage(), recipes_stage(), picture_stage(), parity_stage(), estimate_stage(), timing_stage(),
          shots_stage(), score_stage(), summary_stage()]

PARAMS = Params(
    common=dict(config=CFG, pins=P.read_pins()),
    full=dict(views=int(CFG["views"]["cap"]), warmup=int(CFG["timing"]["warmup"]), repeats=int(CFG["timing"]["repeats"]),
              layout_views=int(CFG["views"]["layouts"])),
    quick=dict(views=int(CFG["views"]["quick"]), warmup=int(CFG["timing"]["warmup"]), repeats=int(CFG["timing"]["quick_repeats"]),
               layout_views=int(CFG["views"]["quick_layouts"])),
)

TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)


def main() -> None:
    PIPE.main()


if __name__ == "__main__":
    main()
