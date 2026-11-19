"""
Idea 166 (real scene harness): MEASUREMENT ONLY. The baselines of the scene (draw_all, obj_frustum, obj_frustum_pyr and
its twin obj_frustum_pyr_b, the A/A control) timed on the scene sizes S10, S40 and S160 with the walk-through mix, the
slow, the fast and the in-place camera paths. It decides nothing about a winner. No network anywhere in this idea.

Stages (the pipeline engine of playground/_shared):

    source     the pins; the scene manifest (layouts and paths, sha256 pinned)
    tool       the native tool at its pin; its selfcheck; its scene selfcheck (one object == whole mesh; frustum == reference)
    scene      the scene and path text files the tool reads (written into this stage's folder)
    paths      per size and path: the pyramid arm against the untimed reference (wrongly dropped object-frames, reported)
    estimate   the plan (every size, path set, path, seed, arm) and the full-run minutes from the quick run's measured rate;
               shrink order (S160 rounds, then S160 paths, then S160 frames) when over 180 minutes, printed loudly
    timing     per run: the tool's scene mode (all arms, shuffled rounds, GPU timer queries, host decide and submit)
    score      ratios against draw_all with 95 % bootstrap ranges over paths; the A/A control per size; objects and triangles
               drawn; the share removed by the frustum and by the pyramid; rows missing
    summary    gate_summary.md; the measurement decision by GateSpec; the quick run also writes quick_rates.json and a
               full-run projection

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

Plan: .ignore/implementation/plan_real_scene_harness.md. Frame rule: plain arms max(GPU, submit) + decide; pyramid arms
max(GPU, submit + decide) (their decisions are interleaved with the submits; see the README).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
import flow_math as F  # noqa: E402
import scene_text as T  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from guard_report import GuardReport  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from cpu_network_rule import refuse_cpu_training_env  # noqa: E402

CONFIG_NAME = "real_scene_harness.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
SCENE_DIR = fc.REPO / CFG["scene_dir"]
ARMS: List[str] = list(CFG["arms"])
SIZES: List[str] = list(CFG["sizes"])
QUICK_RATES = fc.REPO / "playground" / "_output" / IDEA.name / "quick" / "quick_rates.json"
RENDERER = CFG["renderer_required"]
LIMIT_MIN = float(CFG["estimate_limit_minutes"])
DECLARED = ("MEASUREMENT ONLY, PROPOSED (not declared; the owner confirms). The decision is the timing's usability "
            "(A/A control, every row present), never a verdict on a method. It names the strongest baseline per size.")
GATE = ("MEASUREMENT ONLY: the timing is usable when, for every scene size, the A/A control is within 0.25 % of 1 with a "
        "half-width of at most 0.5 % and every row is present")
GATE_SPEC = GateSpec(
    quantifier="every", unit="scene size",
    criteria=(Criterion("aa_abs_error", "<=", float(CFG["aa_ratio_max"])),
              Criterion("aa_halfwidth", "<=", float(CFG["aa_half_width_max"])),
              Criterion("rows_missing", "==", 0)),
    quantifier_phrase="for every scene size",
    min_units=len(SIZES),
    model_scored=False,
    baseline="none: a measurement. The A/A control (the twin pyramid arm timed against the pyramid arm) is the noise control",
    min_views_full=9, min_seeds_full=3,
    notes="FAIL means a size's timing is not trustworthy (its control is outside the limits, or a row is missing); it never "
          "says that a baseline is faster or slower. Wrongly dropped object-frames are reported only.")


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


def _plan(mode: str, triangles: Dict[str, int]) -> Dict[str, Any]:
    """The runs of this mode: every size, path set, path and seed; the arms; the rounds (warm-up + timed)."""
    sizes = _sizes(mode)
    runs = [[s, name, path, seed] for s in sizes for name, paths in _sets(mode).items() for path in paths
            for seed in _seeds(mode)]
    total = int(CFG["quick"]["rounds_total"]) if mode == "quick" else int(CFG["rounds_total"])
    return {"sizes": {s: {"frames": int(CFG["frames_per_sample"][s]), "triangles": int(triangles[s])} for s in sizes},
            "runs": runs, "arms": ARMS, "rounds": total, "startup_s": float(CFG["startup_s"]),
            "warmup": int(CFG["warmup"])}


def _read_run(path: Path) -> Dict[str, Any]:
    """The meta lines and the rows of one tool CSV."""
    meta: Dict[str, str] = {}
    body = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if "=" in line:
                k, v = line[1:].split("=", 1)
                meta[k.strip()] = v.strip()
            elif ":" in line:
                k, v = line[1:].split(":", 1)
                meta[k.strip()] = v.strip()
        else:
            body.append(line)
    rows = list(csv.DictReader(body))
    return {"meta": meta, "rows": rows}


def _rates_by_size(rates_s10: Dict[str, float], triangles: Dict[str, int]) -> Dict[str, Dict[str, float]]:
    """Each arm's quick frame time scaled by the scene's triangle total (rough; see the README)."""
    base = float(triangles["S10"])
    return {arm: {s: rates_s10[arm] * float(triangles[s]) / base for s in triangles} for arm in rates_s10}


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check(CFG["pins"])
        man = json.loads((SCENE_DIR / "scene_manifest.json").read_text(encoding="utf-8"))
        sizes = {}
        for s in ctx.p["sizes"]:
            f = man["files"][s]
            sizes[s] = {"objects": int(f["objects"]), "triangles": int(f["triangles_total"]), "layout": f["layout"],
                        "paths": f["paths"], "layout_sha256": f["layout_sha256"]}
        print("  scene sizes: " + ", ".join(f"{s} {v['objects']} objects {v['triangles']} triangles" for s, v in sizes.items()))
        return {"sizes": sizes}
    return Stage("source", guarded(fn), "the pins; the scene manifest (layouts and paths, sha256 pinned)")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        fc.run([TOOL, "--mode", "selfcheck"], cwd=fc.REPO, log=ctx.stage_dir / "self_check.log")
        fc.run([TOOL, "--mode", "scene_selfcheck"], cwd=fc.REPO, log=ctx.stage_dir / "scene_self_check.log")
        return {"tool": CFG["tool"], "tool_sha256": CFG["tool_sha256"], "self_check": _rel(ctx, ctx.stage_dir / "self_check.log"),
                "scene_self_check": _rel(ctx, ctx.stage_dir / "scene_self_check.log")}
    return Stage("tool", guarded(fn), "the native tool at its pin, its selfcheck and its scene selfcheck")


def scene_stage() -> Stage:
    def fn(ctx: Context):
        files = {}
        for s in ctx.p["sizes"]:
            scene = T.write_scene_text(s, build=SCENE_DIR, out=ctx.stage_dir)
            paths = T.write_path_texts(s, build=SCENE_DIR, out=ctx.stage_dir)
            files[s] = {"scene": _rel(ctx, scene), "paths": {p.name.split(".")[1]: _rel(ctx, p) for p in paths}}
        return {"scene_files": files}
    return Stage("scene", guarded(fn), "the scene and path text files the tool reads, written into this stage")


def paths_stage() -> Stage:
    def fn(ctx: Context):
        log_dir = ctx.stage_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        checks: Dict[str, Dict[str, int]] = {}
        for s in ctx.p["sizes"]:
            for name, paths in _sets(ctx.mode).items():
                for path in paths:
                    txt = ctx.root / ctx.out["scene_files"][s]["paths"][path]
                    scene = ctx.root / ctx.out["scene_files"][s]["scene"]
                    key = f"{s}|{path}"
                    log = log_dir / f"pyr_{s}_{path}.log"
                    fc.run([TOOL, "--mode", "pyr_selfcheck", "--scene", scene, "--path", txt,
                            "--frames", str(int(CFG["pyr_check_frames"]))], cwd=fc.REPO, log=log, ok_codes=(0, 1))
                    text = log.read_text(encoding="utf-8")
                    try:
                        chk = F.parse_pyr_check(text)  # the tool's one machine-readable PYR_CHECK line
                    except ValueError as exc:
                        raise fc.StepFailed(f"cannot read the PYR_CHECK line for {key}: {exc}; see {_rel(ctx, log)}") from exc
                    ref, dropped, twin = chk["visible"], chk["dropped"], chk["twin_diff"]
                    if twin != 0:
                        raise fc.StepFailed(f"the twin arm kept other objects than the pyramid arm for {key}: {twin} frames")
                    checks[key] = {"reference_visible": ref, "wrongly_dropped": dropped}
        return {"reference_checks": checks}
    return Stage("paths", guarded(fn), "per size and path: the pyramid arm against the untimed reference (wrongly dropped counted)")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        triangles = {s: v["triangles"] for s, v in ctx.out["sizes"].items()}
        plan = _plan(ctx.mode, triangles)
        if ctx.mode != "full":
            (ctx.stage_dir / "estimate.json").write_text(json.dumps({"plan_runs": len(plan["runs"]),
                                                                    "note": "quick: the estimate is written at the summary"}, indent=1), encoding="utf-8")
            return {"plan": plan, "estimate": _rel(ctx, ctx.stage_dir / "estimate.json")}
        if not QUICK_RATES.is_file():
            raise fc.StepFailed("no measured rate: run the quick run first (its summary writes quick_rates.json)")
        stored = json.loads(QUICK_RATES.read_text(encoding="utf-8"))
        if stored.get("tool_sha256") != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{QUICK_RATES.name} was made by tool {stored.get('tool_sha256')!s:.16}, the pinned tool is "
                                f"{CFG['tool_sha256'][:16]}: run the quick run again (the rates of another tool are refused)")
        rates_s10 = {k: float(v) for k, v in stored["frame_ns"].items()}
        rates = _rates_by_size(rates_s10, triangles)
        est = F.estimate_minutes(plan, rates)
        notes: List[str] = []
        if est["minutes"] > LIMIT_MIN:
            print(f"  ESTIMATE OVER {LIMIT_MIN:.0f} MINUTES: {est['minutes']:.0f} min; applying the shrink order")
            plan, notes = F.shrink(plan, rates, LIMIT_MIN)
            est = F.estimate_minutes(plan, rates)
            for n in notes:
                print("  shrink: " + n)
            if est["minutes"] > LIMIT_MIN:
                print(f"  STILL OVER {LIMIT_MIN:.0f} MINUTES after the shrink order: {est['minutes']:.0f} min")
        payload = {"minutes": round(est["minutes"], 1), "per_size_minutes": {k: round(v, 1) for k, v in est["per_size"].items()},
                   "limit_minutes": LIMIT_MIN, "shrink_notes": notes, "runs": len(plan["runs"]),
                   "rates_ns_per_frame": {a: {s: round(v, 1) for s, v in d.items()} for a, d in rates.items()},
                   "basis": CFG["estimate_basis"]}
        (ctx.stage_dir / "estimate.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
        print(f"  full-run estimate: {est['minutes']:.1f} minutes over {len(plan['runs'])} runs")
        return {"plan": plan, "estimate": _rel(ctx, ctx.stage_dir / "estimate.json"), "estimate_minutes": est["minutes"],
                "shrink_notes": notes}
    return Stage("estimate", guarded(fn), "the plan of every run and the full-run minutes from the quick run's measured rate")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        plan = ctx.out["plan"]
        guard = GuardReport()
        outputs: Dict[str, str] = {}
        log_dir = ctx.stage_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        for size, name, path, seed in plan["runs"]:
            total = int(plan.get("rounds_for", {}).get(size, plan["rounds"]))
            repeats = total - int(plan["warmup"])
            frames = int(plan["sizes"][size]["frames"])
            key = f"{size}_{name}_{path}_seed{seed}"
            out = ctx.stage_dir / f"{key}.csv"
            fc.run([TOOL, "--mode", "scene", "--scene", ctx.root / ctx.out["scene_files"][size]["scene"],
                    "--path", ctx.root / ctx.out["scene_files"][size]["paths"][path],
                    "--arms", ",".join(plan["arms"]), "--frames", str(frames), "--warmup", str(plan["warmup"]),
                    "--repeats", str(repeats), "--order-seed", str(seed), "--out", out],
                   cwd=fc.REPO, log=log_dir / f"{key}.log")
            run = _read_run(out)
            expect_objects = ctx.out["sizes"][size]["objects"]
            expect_tris = ctx.out["sizes"][size]["triangles"]
            got_objects = int(run["meta"].get("objects", -1))
            got_tris = int(run["meta"].get("triangles", -1))
            guard.collect(key, "renderer", run["meta"].get("renderer", ""), RENDERER,
                          RENDERER in run["meta"].get("renderer", ""), "the RTX 3080 renders this run")
            guard.collect(key, "scene loaded", f"{got_objects} objects, {got_tris} triangles",
                          f"{expect_objects} objects, {expect_tris} triangles",
                          got_objects == expect_objects and got_tris == expect_tris, "every object and triangle of the layout")
            outputs[key] = _rel(ctx, out)
        guard.finish(ctx.stage_dir, Incomplete, prefix="BLOCKED: ")
        return {"runs": outputs}
    return Stage("timing", guarded(fn), "per run: the tool's scene mode (all arms, shuffled rounds, GPU timer queries)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        plan = ctx.out["plan"]
        B = int(CFG["bootstrap_resamples"])
        BS = int(CFG["bootstrap_seed"])
        # Per run and arm: the mean over timed rounds of the frame time, objects and triangles, and the timed row count.
        per: Dict[tuple, Dict[str, Any]] = {}
        missing: List[str] = []
        for size, name, path, seed in plan["runs"]:
            total = int(plan.get("rounds_for", {}).get(size, plan["rounds"]))
            repeats = total - int(plan["warmup"])
            key = f"{size}_{name}_{path}_seed{seed}"
            run = _read_run(ctx.root / ctx.out["runs"][key])
            for arm in plan["arms"]:
                rows = [r for r in run["rows"] if r["arm"] == arm and r["phase"] == "timed"]
                if len(rows) != repeats:
                    missing.append(f"{key} {arm} has {len(rows)} timed rows, expected {repeats}")
                    continue
                frames = [float(r["frame_ns"]) for r in rows]
                per[(size, name, path, seed, arm)] = {
                    "frame_ns": F.median(frames),
                    "objects": sum(float(r["objects_per_frame"]) for r in rows) / len(rows),
                    "triangles": sum(float(r["triangles_per_frame"]) for r in rows) / len(rows)}
        # Per path: the mean over seeds of the arm's run median; the ratio against draw_all for that path.
        rows: List[Dict[str, Any]] = []
        aa_rows: List[Dict[str, Any]] = []
        strongest: Dict[str, str] = {}
        drops = ctx.out["reference_checks"]
        wrong: Dict[str, Dict[str, int]] = {}
        for s in plan["sizes"]:
            wrong[s] = {"wrongly_dropped": sum(v["wrongly_dropped"] for k, v in drops.items() if k.startswith(s + "|")),
                        "reference_visible": sum(v["reference_visible"] for k, v in drops.items() if k.startswith(s + "|"))}
            pooled_ratio: Dict[str, List[float]] = {a: [] for a in ARMS}
            pooled_ns: Dict[str, List[float]] = {a: [] for a in ARMS}
            aa_ratios: List[float] = []
            for name, plist in _sets(ctx.mode).items():
                for path in plist:
                    seeds = [seed for (sz, n, p, seed) in plan["runs"] if sz == s and n == name and p == path]
                    if not seeds:
                        continue
                    ns = {}
                    for arm in ARMS:
                        vals = [per[(s, name, path, seed, arm)] for seed in seeds if (s, name, path, seed, arm) in per]
                        if vals:
                            ns[arm] = sum(v["frame_ns"] for v in vals) / len(vals)
                    if "draw_all" not in ns:
                        continue
                    for arm in ARMS:
                        if arm in ns:
                            pooled_ratio[arm].append(ns[arm] / ns["draw_all"])
                            pooled_ns[arm].append(ns[arm])
                    if "obj_frustum_pyr" in ns and "obj_frustum_pyr_b" in ns:
                        aa_ratios.append(ns["obj_frustum_pyr_b"] / ns["obj_frustum_pyr"])
            for arm in ARMS:
                if not pooled_ratio[arm]:
                    continue
                mean, lo, hi = F.mean_with_range(pooled_ratio[arm], B, BS, f"{s}|{arm}")
                objs = [per[k]["objects"] for k in per if k[0] == s and k[4] == arm]
                tris = [per[k]["triangles"] for k in per if k[0] == s and k[4] == arm]
                rows.append({"size": s, "arm": arm, "ratio_vs_draw_all": mean, "lo": lo, "hi": hi,
                             "frame_us_mean": sum(pooled_ns[arm]) / len(pooled_ns[arm]) / 1000.0,
                             "objects_mean": sum(objs) / len(objs) if objs else None,
                             "triangles_mean": sum(tris) / len(tris) if tris else None,
                             "paths": len(pooled_ratio[arm])})
            if aa_ratios:
                aa = F.aa_control(aa_ratios, B, BS, f"aa|{s}")
                aa_rows.append({"size": s, **aa, "paths": len(aa_ratios)})
            frames_by_arm = {a: sum(pooled_ns[a]) / len(pooled_ns[a]) for a in ARMS if pooled_ns[a]}
            base = {a: v for a, v in frames_by_arm.items() if a in ("draw_all", "obj_frustum", "obj_frustum_pyr")}
            if base:
                strongest[s] = min(base, key=base.get)
        # Shares removed (objects): by the frustum against draw_all, by the pyramid against the frustum.
        shares: Dict[str, Dict[str, float]] = {}
        for s in plan["sizes"]:
            def mean_objs(arm: str) -> float:
                vals = [v["objects"] for k, v in per.items() if k[0] == s and k[4] == arm]
                return sum(vals) / len(vals) if vals else 0.0
            d, f_, p = mean_objs("draw_all"), mean_objs("obj_frustum"), mean_objs("obj_frustum_pyr")
            if d > 0:
                shares[s] = {"removed_by_frustum": F.share_removed(d, f_) if f_ else 0.0,
                             "removed_by_pyramid_of_frustum": F.share_removed(f_, p) if f_ else 0.0,
                             "kept_by_pyramid_of_all": p / d}
        scores = {"rows": rows, "aa": aa_rows, "missing": missing, "strongest_baseline": strongest,
                  "shares": shares, "wrongly_dropped": wrong, "bootstrap": {"resamples": B, "seed": BS}}
        (ctx.stage_dir / "scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
        print(f"  rows {len(rows)}, A/A rows {len(aa_rows)}, missing {len(missing)}")
        return {"scores": _rel(ctx, ctx.stage_dir / "scores.json")}
    return Stage("score", guarded(fn), "ratios against draw_all with 95 % bootstrap ranges, the A/A control, shares, rows missing")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
        decide_rows = []
        for s in ctx.p["sizes"]:
            aa = next((a for a in scores["aa"] if a["size"] == s), None)
            miss = sum(1 for m in scores["missing"] if m.startswith(f"{s}_"))
            if aa is None:
                decide_rows.append({"unit": s, "aa_abs_error": float("inf"), "aa_halfwidth": float("inf"), "rows_missing": miss})
                continue
            decide_rows.append({"unit": s, "aa_abs_error": aa["aa_abs_error"], "aa_halfwidth": aa["aa_halfwidth"],
                                "rows_missing": miss})
        expected = len(SIZES) if ctx.mode == "full" else len(ctx.p["sizes"])
        result = GATE_SPEC.evaluate(decide_rows, expected=expected)
        if ctx.mode != "full":
            rates = {}
            for arm in ARMS:
                vals = [float(r["frame_ns"]) for r in _all_timed_rows(ctx) if r["arm"] == arm]
                if vals:
                    rates[arm] = F.median(vals)
            QUICK_RATES.parent.mkdir(parents=True, exist_ok=True)
            QUICK_RATES.write_text(json.dumps({"frame_ns": rates, "tool_sha256": fc.sha256_file(TOOL),
                                               "source": ctx.root.as_posix(),
                                               "sizes": ctx.p["sizes"], "note": "measured in the quick run at S10"}, indent=1),
                                   encoding="utf-8")
            print("  quick frame ns: " + ", ".join(f"{a} {v / 1000:.1f} us" for a, v in rates.items()))
            # The full-run projection from these rates: every arm, size, path set, path and seed (always written).
            man = json.loads((SCENE_DIR / "scene_manifest.json").read_text(encoding="utf-8"))
            tris_all = {sz: int(man["files"][sz]["triangles_total"]) for sz in SIZES}
            full_plan = _plan("full", tris_all)
            full_rates = _rates_by_size(rates, tris_all)
            est = F.estimate_minutes(full_plan, full_rates)
            notes: List[str] = []
            if est["minutes"] > LIMIT_MIN:
                print(f"  ESTIMATE OVER {LIMIT_MIN:.0f} MINUTES: {est['minutes']:.0f} min; the shrink order applies in the full run")
                full_plan, notes = F.shrink(full_plan, full_rates, LIMIT_MIN)
                est = F.estimate_minutes(full_plan, full_rates)
            proj = {"tool_sha256": fc.sha256_file(TOOL), "minutes": round(est["minutes"], 1), "per_size_minutes": {k: round(v, 1) for k, v in est["per_size"].items()},
                    "runs": len(full_plan["runs"]), "arms": ARMS, "shrink_notes": notes, "limit_minutes": LIMIT_MIN,
                    "from": "this quick run's rates (S10), scaled by each size's triangle total (rough)"}
            (ctx.stage_dir / "estimate_projection.json").write_text(json.dumps(proj, indent=1), encoding="utf-8")
            print(f"  full-run projection from this quick run: {proj['minutes']} minutes over {proj['runs']} runs")
        lines = _summary_lines(ctx, scores, decide_rows)
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:12]))
        for k, v in scores["strongest_baseline"].items():
            ctx.metrics[f"strongest_{k}"] = v
        for a in scores["aa"]:
            ctx.metrics[f"aa_abs_error_{a['size']}"] = round(a["aa_abs_error"], 6)
            ctx.metrics[f"aa_halfwidth_{a['size']}"] = round(a["aa_halfwidth"], 6)
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the measurement decision by GateSpec")


def _all_timed_rows(ctx: Context) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for rel in ctx.out["runs"].values():
        out.extend(r for r in _read_run(ctx.root / rel)["rows"] if r["phase"] == "timed")
    return out


def _summary_lines(ctx: Context, scores: Dict[str, Any], decide_rows: List[Dict[str, Any]]) -> List[str]:
    lines = ["# Idea 166: real scene harness, measurement summary", "",
             "MEASUREMENT ONLY. This idea decides nothing about a winner. The decision is the timing's usability.", ""]
    lines += ["## Ratios against draw_all (frame time, 95 % bootstrap range over paths)", "",
              "| size | arm | ratio | range | frame us | objects drawn | triangles drawn | paths |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in scores["rows"]:
        lines.append(f"| {r['size']} | {r['arm']} | {r['ratio_vs_draw_all']:.4f} | {r['lo']:.4f} .. {r['hi']:.4f} | "
                     f"{r['frame_us_mean']:.1f} | {r['objects_mean'] or 0:.2f} | {r['triangles_mean'] or 0:.0f} | {r['paths']} |")
    lines += ["", "## A/A control (obj_frustum_pyr_b against obj_frustum_pyr)", "",
              "| size | ratio | error from 1 | half-width | paths |", "|---|---:|---:|---:|---:|"]
    for a in scores["aa"]:
        lines.append(f"| {a['size']} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | {a['paths']} |")
    lines += ["", "## Strongest baseline per size (lowest mean frame time of the three)", ""]
    for s, arm in scores["strongest_baseline"].items():
        lines.append(f"- {s}: {arm}")
    lines += ["", "## Share of objects removed", ""]
    for s, v in scores["shares"].items():
        lines.append(f"- {s}: by the frustum {100 * v['removed_by_frustum']:.1f} %; by the pyramid (of the frustum's kept) "
                     f"{100 * v['removed_by_pyramid_of_frustum']:.1f} %")
    lines += ["", "## Wrongly dropped by the pyramid arm (reference: an untimed render, reported only)", ""]
    for s, v in scores["wrongly_dropped"].items():
        share = 100.0 * v["wrongly_dropped"] / v["reference_visible"] if v["reference_visible"] else 0.0
        lines.append(f"- {s}: {v['wrongly_dropped']} object-frames of {v['reference_visible']} visible ({share:.3f} %)")
    lines += ["", "## Rows missing", ""] + [f"- {m}" for m in scores["missing"]] + ([] if scores["missing"] else ["- none"])
    lines += ["", "## Notes", "",
              "- Measurement only: no method is passed or failed.",
              "- The pyramid arms use the previous frame's depth (not reprojected); wrongly dropped counts are the report of that.",
              "- Quick runs time one size with few paths: wiring, the A/A control and the estimate only, never a result.", ""]
    return lines


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(sizes=SIZES, sets=CFG["sets"], seeds=CFG["seeds"]),
    quick=dict(sizes=CFG["quick"]["sizes"], sets=CFG["quick"]["sets"], seeds=CFG["quick"]["seeds"]),
)

STAGES = [source_stage(), tool_stage(), scene_stage(), paths_stage(), estimate_stage(), timing_stage(), score_stage(),
          summary_stage()]
TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()
