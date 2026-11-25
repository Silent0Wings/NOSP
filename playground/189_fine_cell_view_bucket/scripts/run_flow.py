"""
Idea 189, stage 0 only: the fresh-ray check (plan_189 section 3) on idea 37's three meshes. Stages 1 to 4 are not built.
The verdict is about validity only: PASS means the measurement is valid. The stop rule outcome (continue or stop) is
reported in the detail and the key metrics, never in the verdict word.

    python scripts/run_flow.py --quick          wiring only; ends INCOMPLETE
    python scripts/run_flow.py                  the full stage 0 run
    python scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402  (_shared, read only)
import stage0_math as M  # noqa: E402  (this idea's pure arithmetic)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "cells.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool_binary"]
SEEDS: Dict[str, Any] = CFG["seeds"]
MAX_ANGLE = float(max(CFG["offsets_deg"]))
NUMBER_OF_NORMALS = 12
PART_NOT_TIME = ("total", "counts")  # keys of timing_s that are not parts

GATE = ("idea 189 stage 0: the fresh-ray check (plan section 3). Validity: for every mesh of idea 37's three, the "
        "seed-0 rebuild equals idea 37's bucket.json (candidate ids and scores, static tree included), the build, "
        "select and score ray sets share no ray, and brute-force parity holds with hits counted. The stop rule (a mesh "
        "counts when its own measure 2 is at least 5 % and its own half-gain angle at least 5 degrees; continue when 2 "
        "of 3 count) is reported and never decides the verdict.")
DECLARED = ("STAGE 0 IS A MEASUREMENT. PASS means only that the measurement is valid. It is never a win, and nothing "
            "is built on it yet. The stop rule outcome (continue or stop) is reported in the detail and the key metrics, "
            "never in the verdict word.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("fidelity_equal", "==", 1), Criterion("sets_disjoint", "==", 1),
              Criterion("parity_ok", "==", 1)),
    quantifier_phrase="for every mesh",
    min_units=3,
    model_scored=False,
    baseline="none: a measurement",
    notes="validity of the measurement only; the stop rule is reported, never gated",
)

STATE: Dict[str, Any] = {}  # set by each stage wrapper: dir, out, mode, metrics, ctx
WALL: Dict[str, float] = {}  # wall time of each finished flow stage, seconds


# -- helpers ----------------------------------------------------------------------------------------------------------
def _rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def _dump(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")


def mesh_specs(mode: str) -> List[Dict[str, str]]:
    """Mesh name, path and pinned hash from idea 37's scenes (first scene of each mesh), and idea 37's stored files."""
    names = CFG["quick_meshes"] if mode == "quick" else CFG["meshes"]
    scenes = json.loads((REPO / CFG["scenes_json"]).read_text(encoding="utf-8"))["scenes"]
    first: Dict[str, Dict[str, Any]] = {}
    for scene in scenes:
        first.setdefault(scene["mesh"], scene)
    out: List[Dict[str, str]] = []
    for name in names:
        if name not in first:
            raise fc.StepFailed(f"{name} is not a mesh of {CFG['scenes_json']}")
        scene = first[name]
        out.append({"name": name, "path": scene["path"], "sha256": scene["sha256"],
                    "bucket": CFG["bucket_template"].format(mesh=name),
                    "report": CFG["bucket_report_template"].format(mesh=name)})
    return out


def stored_in_sample_pct(report_rel: str) -> float:
    """Idea 37's stored 'gain at normal' (mean over its 12 normals, in-sample), in percent."""
    data = json.loads((REPO / report_rel).read_text(encoding="utf-8"))
    return 100.0 * float(data["mean_gain_at_normal"])


def half_text(angle: float, beyond: bool) -> str:
    return f">= {MAX_ANGLE:.0f} (not reached)" if beyond else f"{angle:.2f}"


def stop_sentence(stop: Dict[str, Any]) -> str:
    parts = []
    for name, per in stop["per_mesh"].items():
        parts.append(f"{name}: measure 2 {per['measure2_pct']:.2f} %, half-gain {half_text(per['half_gain_deg'], per['half_gain_beyond_sampled'])} deg, "
                     f"{'counts' if per['counts'] else 'does not count'}")
    return (f"STOP RULE: {stop['outcome']}. {len(stop['counted_meshes'])} of 3 meshes count (each needs its own measure 2 "
            f"at least {stop['measure2_min_pct']:g} % and its own half-gain angle at least {stop['half_gain_min_deg']:g} "
            f"degrees; continue needs {stop['meshes_needed']}). Median half-gain angle {stop['half_gain_median_deg']:.2f} "
            f"degrees (reported). " + "; ".join(parts) + ".")


def timing_table(timings: Dict[str, Dict[str, Any]]) -> List[str]:
    """Rows: one per mesh; columns: each part in seconds and % of that mesh's total; then unaccounted and the flow."""
    any_mesh = next(iter(timings.values()))
    parts = [k for k in any_mesh if k not in PART_NOT_TIME]
    head = "| mesh | " + " | ".join(f"{p} (s, % of total)" for p in parts) + " | total (s) | counts (builds / score calls / rays) |"
    lines = [head, "|---|" + "---:|" * (len(parts) + 2)]
    sums: Dict[str, float] = {p: 0.0 for p in parts}
    for name, t in timings.items():
        total = float(t["total"])
        cells = []
        for p in parts:
            s = float(t.get(p, 0.0))
            sums[p] += s
            cells.append(f"{s:.2f} ({100.0 * s / total:.1f} %)" if total > 0 else f"{s:.2f}")
        c = t["counts"]
        lines.append(f"| {name} | " + " | ".join(cells) + f" | {total:.2f} | "
                     f"{c['builds']} / {c['score_calls']} / {c['rays_scored']} |")
    all_total = sum(float(t["total"]) for t in timings.values())
    lines.append("| all meshes | " + " | ".join(
        f"{sums[p]:.2f} ({100.0 * sums[p] / all_total:.1f} %)" if all_total > 0 else f"{sums[p]:.2f}"
        for p in parts) + f" | {all_total:.2f} | |")
    flow = ", ".join(f"{k} {v:.1f} s" for k, v in WALL.items())
    lines.append(f"| flow stages (wall time) | {flow} | | | |")
    real = {p: sums[p] for p in parts if p != "unaccounted"}
    top = max(real, key=lambda p: real[p])
    lines += ["", f"The largest part is {top}: {real[top]:.1f} s of {all_total:.1f} s across the meshes "
                  f"({100.0 * real[top] / all_total:.0f} %)." if all_total > 0 else "No time was measured.", ""]
    return lines


def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout (shared code has none). Past the timeout the stage
    is a step failure (ERROR); the abandoned thread ends with the process. The tool is given the remaining time with
    --deadline-s, so it stops itself too."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # handed back to the caller unchanged
            box["exc"] = exc

    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise fc.StepFailed(f"stage {name} passed its {timeout_s:.0f} s timeout")
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


def _stage(name: str, body: Callable[[], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        STATE.update(dir=ctx.stage_dir, out=ctx.out, mode=ctx.mode, metrics=ctx.metrics, ctx=ctx)
        t0 = time.monotonic()
        try:
            return run_timed(name, body, float(CFG["stage_limits"][name]["timeout_s"]))
        finally:
            WALL[name] = time.monotonic() - t0
    return Stage(name, fn, doc)


# -- stage bodies (no arguments; they read STATE and return the stage outputs) ----------------------------------------
def body_source() -> Dict[str, Any]:
    ok, why = M.seeds_disjoint(SEEDS["build_37"], SEEDS["build"], SEEDS["select"], SEEDS["score"])
    if not ok:
        raise fc.StepFailed(f"the seeds are not disjoint: {why}")
    specs = mesh_specs(STATE["mode"])
    missing = [s["path"] for s in specs if not (REPO / s["path"]).is_file()]
    if missing:
        raise Incomplete(f"mesh file(s) missing: {missing}")
    no_bucket = [s["bucket"] for s in specs if not (REPO / s["bucket"]).is_file()]
    if no_bucket:
        raise Incomplete("idea 37's stored buckets are missing (its full run writes them): " + ", ".join(no_bucket))
    no_report = [s["report"] for s in specs if not (REPO / s["report"]).is_file()]
    if no_report:
        raise Incomplete("idea 37's build reports are missing: " + ", ".join(no_report))
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool_binary']} is not built; build it with playground\\189_fine_cell_view_bucket\\"
                         "cpp\\build_tool.bat (about 5 minutes)")
    print(f"  {len(specs)} meshes, seeds 0 (37), {SEEDS['build']} (A), {SEEDS['select']} (B), "
          f"{SEEDS['score']} (C)", flush=True)
    return {"meshes": specs}


def body_selfcheck() -> Dict[str, Any]:
    fc.run([str(TOOL), "--self-check"], cwd=REPO, log=STATE["dir"] / "self_check.log")
    return {}


def body_stage0() -> Dict[str, Any]:
    limit = float(CFG["stage_limits"]["stage0"]["timeout_s"])
    started = time.monotonic()
    raw: Dict[str, str] = {}
    for spec in STATE["out"]["meshes"]:
        remaining = limit - (time.monotonic() - started) - 10.0
        if remaining <= 0:
            raise fc.StepFailed("stage 0 ran out of its time before every mesh was measured")
        out_dir = STATE["dir"] / spec["name"]
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [str(TOOL), "--stage0",
               "--mesh", str(REPO / spec["path"]), "--sha256", spec["sha256"],
               "--bucket", str(REPO / spec["bucket"]), "--out", str(out_dir), "--name", spec["name"],
               "--build-seed", str(SEEDS["build"]), "--select-seed", str(SEEDS["select"]),
               "--score-seeds", ",".join(str(s) for s in SEEDS["score"]),
               "--grids", ",".join(str(g) for g in CFG["grids_measure1"]),
               "--grid", str(CFG["grid_measure2"]),
               "--offsets", ",".join(str(o) for o in CFG["offsets_deg"]),
               "--azimuths", str(CFG["azimuths"]), "--stride", str(CFG["parity_stride"]),
               "--deadline-s", f"{remaining:.0f}"]
        fc.run(cmd, cwd=REPO, log=STATE["dir"] / f"{spec['name']}.log")
        raw[spec["name"]] = str(out_dir / "stage0.json")
    return {"raw": raw}


def body_score() -> Dict[str, Any]:
    validity: List[Dict[str, Any]] = []
    per: Dict[str, Any] = {}
    m2_pct: Dict[str, float] = {}
    half: Dict[str, Any] = {}
    timings: Dict[str, Any] = {}
    report_of = {s["name"]: s["report"] for s in STATE["out"]["meshes"]}
    for name, path in STATE["out"]["raw"].items():
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        fid = raw["fidelity"]
        fidelity_ok = bool(fid["candidates_equal"]) and bool(fid["scores_equal"])
        par = raw["parity"]
        parity_ok = (bool(par["full"]) and int(par["ray_hits"]) > 0 and int(par["ray_checks"]) > 0
                     and int(par["cull_checks"]) > 0)
        validity.append(M.validity_row(name, fidelity_ok, bool(raw["disjoint"]), parity_ok))
        m2_rows = raw["measure2"]["rows"]
        m2 = M.gain_pct(m2_rows)
        curve = [(0.0, m2)] + [
            (float(theta), M.gain_pct([r for r in raw["measure3"] if r["offset_deg"] == theta]))
            for theta in CFG["offsets_deg"]]
        angle = M.half_gain_angle(curve)
        cells_on_sah = sum(1 for r in raw["measure2"]["select"] if int(r["chosen_candidate"]) == -1)
        m2_pct[name] = m2
        half[name] = angle
        timings[name] = raw["timing_s"]
        per[name] = {
            "measure1_pct_by_grid": {str(g): M.gain_pct([r for r in raw["measure1"] if r["grid"] == g])
                                     for g in CFG["grids_measure1"]},
            "measure1_mean_normal_pct_by_grid": {str(g): M.mean_normal_gain_pct(
                [r for r in raw["measure1"] if r["grid"] == g]) for g in CFG["grids_measure1"]},
            "measure2_pct": m2,
            "measure2_mean_normal_pct": M.mean_normal_gain_pct(m2_rows),
            "stored_37_in_sample_mean_gain_at_normal_pct": stored_in_sample_pct(report_of[name]),
            "cells_on_sah": cells_on_sah,
            "cells_total": NUMBER_OF_NORMALS,
            "curve_deg_pct": curve,
            "half_gain_deg": angle,
            "fidelity_ok": fidelity_ok,
            "fidelity_mismatches": fid["mismatches"][:20],
            "parity": par,
            "shared_rays": int(raw["shared_rays"]),
        }
    stop = M.stop_rule(m2_pct, half, MAX_ANGLE, CFG["stop_rule"])
    path = STATE["dir"] / "stage0_numbers.json"
    _dump(path, {"per_mesh": per, "stop_rule": stop, "validity": validity, "timing_s": timings})
    print("  " + stop_sentence(stop), flush=True)
    return {"numbers_file": _rel(path), "validity": validity, "stop": stop}


def body_summary() -> Dict[str, Any]:
    ctx: Context = STATE["ctx"]
    out = STATE["out"]
    stop = out["stop"]
    numbers = json.loads((REPO / out["numbers_file"]).read_text(encoding="utf-8"))
    per_mesh = numbers["per_mesh"]

    ctx.metrics["stop_rule_continue"] = 1.0 if stop["outcome"] == "continue" else 0.0
    ctx.metrics["stop_rule_counted_meshes"] = float(len(stop["counted_meshes"]))
    ctx.metrics["stop_rule_half_gain_median_deg"] = float(stop["half_gain_median_deg"])
    for name, p in per_mesh.items():
        ctx.metrics[f"measure2_gain_pct_{name}"] = float(p["measure2_pct"])
        ctx.metrics[f"measure2_mean_normal_pct_{name}"] = float(p["measure2_mean_normal_pct"])
        ctx.metrics[f"stored_37_in_sample_pct_{name}"] = float(p["stored_37_in_sample_mean_gain_at_normal_pct"])
        ctx.metrics[f"half_gain_deg_{name}"] = M.half_gain_value(p["half_gain_deg"], MAX_ANGLE)
        ctx.metrics[f"cells_on_sah_{name}"] = float(p["cells_on_sah"])
        ctx.metrics[f"shared_rays_{name}"] = float(p["shared_rays"])
        for grid, pct in p["measure1_mean_normal_pct_by_grid"].items():
            ctx.metrics[f"measure1_mean_normal_pct_g{grid}_{name}"] = float(pct)

    lines = [f"# Idea 189 stage 0 summary ({STATE['mode']} run): fresh-ray check", "",
             f"gate: {GATE}", "", DECLARED, "",
             "The validity verdict is in verdict.json (GateSpec, one row per mesh).", "",
             f"**{stop_sentence(stop)}**", "",
             "The stop rule is reported only. It does not change the verdict word.", "",
             "## Validity rows", "",
             "| mesh | fidelity equal to 37's bucket.json | ray sets share no ray | parity ok (hits > 0) | shared rays |",
             "|---|---|---|---|---:|"]
    for row in out["validity"]:
        lines.append(f"| {row['unit']} | {'yes' if row['fidelity_equal'] else 'NO'} | "
                     f"{'yes' if row['sets_disjoint'] else 'NO'} | {'yes' if row['parity_ok'] else 'NO'} | "
                     f"{per_mesh[row['unit']]['shared_rays']} |")
    lines += ["", "## Gains per mesh (percent)", "",
              "Pooled = ratio of sums over all rows (the stop rule reads this). Mean over normals = each of the 12 normals "
              "counts once. The last column is idea 37's stored in-sample 'gain at normal' (mean over normals, seed-0 rays).",
              "",
              "| mesh | measure 1 pooled g32 | measure 1 mean over normals g32 | measure 1 mean over normals g48 | "
              "measure 2 pooled | measure 2 mean over normals | 37 stored in-sample | cells on SAH (of 12) | half-gain angle (deg) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, p in per_mesh.items():
        lines.append(f"| {name} | {p['measure1_pct_by_grid']['32']:.2f} | "
                     f"{p['measure1_mean_normal_pct_by_grid']['32']:.2f} | {p['measure1_mean_normal_pct_by_grid']['48']:.2f} | "
                     f"{p['measure2_pct']:.2f} | {p['measure2_mean_normal_pct']:.2f} | "
                     f"{p['stored_37_in_sample_mean_gain_at_normal_pct']:.2f} | {p['cells_on_sah']} of {p['cells_total']} | "
                     f"{half_text(p['half_gain_deg'], stop['per_mesh'][name]['half_gain_beyond_sampled'])} |")
    lines += ["", "## Gain against offset angle (measure 3, honest trees, on C; angle 0 is measure 2 pooled)", ""]
    for name, p in per_mesh.items():
        curve = ", ".join(f"{theta:g} deg: {gain:.2f} %" for theta, gain in p["curve_deg_pct"])
        lines.append(f"- {name}: {curve}")
    lines += ["", "## Time by part (seconds and % of the mesh's total; from the tool's timing_s)", ""]
    lines += timing_table(numbers["timing_s"])
    lines += ["## What this does not say", "",
              "- A valid measurement is not a win. Nothing here is a method result.",
              "- Measure 1 uses idea 37's trees as built; measure 2 is the honest rebuild; both are scored on fresh rays C.",
              "- Scene rays are not measured here. Idea 37's bench showed a gap between look-at-centre build rays and scene rays.",
              "- The stop rule is the owner's rule (plan section 3). Its outcome is recorded, not enforced.",
              "- The ray audit compares the sets at grid_measure2 (32) per normal. Offset directions (measure 3) are not audited.", ""]
    report = STATE["dir"] / "stage0_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(timing_table(numbers["timing_s"])), flush=True)

    if STATE["mode"] == "quick":
        raise Incomplete(f"quick run: one mesh, wiring only, never a result (the stop rule reads {stop['outcome']})")
    result = GATE_SPEC.evaluate(out["validity"], expected=len(CFG["meshes"]))
    return ctx.decide_gate(result, report=_rel(report), note=f"{DECLARED} {stop_sentence(stop)}")


STAGES = [
    _stage("source", body_source, "seeds, meshes, idea 37's stored buckets and reports, the tool binary"),
    _stage("selfcheck", body_selfcheck, "nosp_x189_cells --self-check: seeds, seed-0 reproduction, jitter, parity"),
    _stage("stage0", body_stage0, "the tool per mesh: ray audit, fidelity, measures 1 to 3, parity, timing"),
    _stage("score", body_score, "validity rows, gains, half-gain angle, cells on SAH and the stop rule (stage0_math)"),
    _stage("summary", body_summary, "stage0_summary.md with the timing table, and the validity decision (GateSpec)"),
]
PARAMS = Params(
    full=dict(meshes=list(CFG["meshes"])),
    quick=dict(meshes=list(CFG["quick_meshes"])),
)
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
