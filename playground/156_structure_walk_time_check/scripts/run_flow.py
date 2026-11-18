"""
Idea 156 - structure walk time check (owner item 80, todo structure-time-check), on the shared pipeline engine.
Plan: .ignore/implementation/plan_structure_walk_time_check.md

The structure-selection ideas (14, 40, 46, 65, 71, 76, 141-144; held: 128, 133, 143, 142 re-run) gate on COUNTED
operations (node tests x 1.0 + triangle tests x 1.2). Idea 55 turned the count into a time with one price per
structure, on the bunny. This flow measures the real wall time of the walk, per view and per structure, on the same
rays, and puts it beside the count: does "fewer counted operations" mean "less time"?

No network: nothing is learned, nothing runs on the GPU. The walks are CPU walks in those ideas, so they are timed
on the CPU (one pinned core, high priority, warm, shuffled rounds, an A/A copy as the noise control).

    build     cpp/build_tool.bat -> build-variants/x156/bin/nosp_x156_walk_time.exe, the pins, the tool's selfcheck
    poses     per mesh: nosp_datagen --dump-poses (the one pose generator), then the views to time: the held-out
              views of the interleaved and cap_holdout folds, evenly thinned
    estimate  full mode: the quick run's measured seconds scaled to this run; over the budget is INCOMPLETE
    measure   per unit (mesh x config): the tool counts and times every structure on every chosen view
    score     per unit: the A/A control, correlation, counted-best against fastest, time headroom of a per-view choice
    summary   the gate (GateSpec: a measurement check) and gate_summary.md with the findings

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import walk_time_core as W  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG_NAME = "walk_time.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
UNITS: List[Dict[str, str]] = list(CFG["units"])
MEMBERS: List[str] = list(CFG["members"])
QUICK = CFG["quick"]

GATE = CFG["gate"]
GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh x config",
    criteria=(Criterion("structures_not_timed", "==", 0),
              Criterion("views_missing", "==", 0),
              Criterion("hit_mismatch", "==", 0),
              Criterion("aa_abs_error", "<=", float(CFG["aa_max_abs_error"]))),
    quantifier_phrase="for every mesh x config unit",
    min_units=len(UNITS),
    model_scored=False,
    baseline="none: a measurement check. The A/A copy (the same tree in other memory, timed in the same shuffled "
             "rounds) is the noise control",
    min_views_full=2 * int(CFG["views_per_split"]), min_seeds_full=1,
    notes="no network and no learned arm; the gate says the timing is usable, never that a structure wins. Whether "
          "the counted-best structure is the fastest, the correlation and the time headroom are findings, reported, "
          "never gated")
DECLARED = "Gate DECLARED: confirmed by the owner 2026-11-18 (multiple choice) (plan_structure_walk_time_check.md section 3)"


# -- pure rules (tested without binaries) ---------------------------------------------------------

def mesh_args(mesh: str) -> List[Any]:
    """The bunny is the tools' own SHA-checked default. Any other mesh is checked here and passed by path."""
    entry = CFG["meshes"][mesh]
    if entry is None:
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise Incomplete(f"{entry['path']} is missing; the unit cannot be timed without its mesh")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def unit_dir(unit: str) -> str:
    return unit.replace("/", "_")


def pin_problems(pins: Mapping[str, str], tool_sha: str) -> List[str]:
    """Empty or changed pins, as text. The tool's own pin is checked after the build."""
    problems = [f"{rel}: not pinned" for rel, want in pins.items() if not want]
    for rel, want in pins.items():
        path = fc.REPO / rel
        if want and (not path.is_file() or fc.sha256_file(path) != want):
            problems.append(f"{rel}: changed since it was pinned (re-check the copied code, then re-pin)")
    if not tool_sha:
        problems.append("tool_sha256: not pinned")
    return problems


def measure_args(poses: Path, views_file: Path, out: Path, mesh: str, config: str, p: Mapping[str, Any]) -> List[Any]:
    c = CFG["configs"][config]
    return [TOOL, "measure", "--poses", poses, "--out", out, *mesh_args(mesh), "--rays", str(int(p["rays"])),
            "--bucket", str(c["bucket"]), "--depth", str(c["depth"]), "--bins", str(c["bins"]),
            "--ct", repr(float(CFG["ct"])), "--ci", repr(float(CFG["ci"])), "--views-file", views_file,
            "--warmup", str(int(p["warmup"])), "--repeats", str(int(p["repeats"])),
            "--min-sample-ms", repr(float(CFG["min_sample_ms"])), "--core", str(int(CFG["core"])),
            "--order-seed", str(int(CFG["order_seed"])), "--aa-of", CFG["aa_of"]]


def gate_row(unit: str, score: Mapping[str, Any]) -> Dict[str, Any]:
    return {"unit": unit, **{c.metric: score[c.metric] for c in GATE_SPEC.criteria}}


def reference_prices() -> Dict[str, float]:
    """Idea 55's recorded nanoseconds per composite unit, per structure; {} when its verdict is not on disk."""
    path = fc.REPO / CFG["reference_prices"]["verdict"]
    if not path.is_file():
        return {}
    found: Dict[str, float] = {}

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                for m in MEMBERS:
                    if k == CFG["reference_prices"]["key_format"].format(entrant=m) and isinstance(v, (int, float)):
                        found[m] = float(v) * 1e6  # ms -> ns
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(json.loads(path.read_text(encoding="utf-8")))
    return found


def estimate_line(est: Mapping[str, Any]) -> str:
    parts = [f"{u} {'no quick timing' if s is None else f'{s:.0f} s'}" for u, s in est["per_unit"].items()]
    total = est["total_seconds"]
    return ("estimate: network rows 0 (no network, nothing learned); measure "
            + ("unknown" if total is None else f"about {total:.0f} s ({total / 3600.0:.2f} h)")
            + ": " + ", ".join(parts) + "; every other stage is seconds")


def table_rows(unit: str, score: Mapping[str, Any]) -> List[List[str]]:
    rows: List[List[str]] = []
    for scope in ("all", *W.SPLITS):
        s = score.get(scope)
        if not s:
            continue
        for m, v in s["per_member"].items():
            rows.append([unit, scope, m, repr(v["composite_per_ray_pooled"]), repr(v["ns_per_ray_pooled"]),
                         repr(v["ns_per_composite_unit_median"]), repr(v["ns_per_composite_unit_p05"]),
                         repr(v["ns_per_composite_unit_p95"]), repr(v["counted_best_share"]), repr(v["fastest_share"]),
                         repr(v["across_views_pearson"])])
    return rows


def summary_lines(mode: str, scores: Mapping[str, Mapping[str, Any]], prices: Mapping[str, float],
                  estimate: Optional[Mapping[str, Any]]) -> List[str]:
    f, pct = W.fmt, (lambda v: W.fmt(100.0 * v, 1) if isinstance(v, (int, float)) else "n/a")
    lines = [f"# {IDEA.name} - gate summary ({mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
             "A measurement idea: no network, nothing learned. The walks are the CPU walks the selection ideas count "
             "(the common kernel, counters compiled out), timed on one pinned core.", "",
             "## The measurement check (the gate)", "",
             "| unit | triangles | views | structures not timed | views missing | hit mismatches | A/A pooled ratio "
             "(95 % CI) | A/A per-view error p95 | gate |", "|---|---:|---:|---:|---:|---:|---|---:|---|"]
    for unit, s in scores.items():
        aa = s.get("aa") or {}
        ok = "pass" if GATE_SPEC.unit_passes(gate_row(unit, s)) else "fail"
        views = (s.get("all") or {}).get("views", "n/a")
        lines.append(f"| {unit} | {s['triangles']} | {views} | {s['structures_not_timed']} | {s['views_missing']} | "
                     f"{s['hit_mismatch']} | {f(aa.get('pooled_ratio'))} ({f(aa.get('ci_low'))} - {f(aa.get('ci_high'))}) | "
                     f"{pct(aa.get('per_view_abs_error_p95'))} % | {ok} |")
    lines += ["", "## Finding: does the count order structures as the clock does? (reported, not gated)", "",
              "| unit | views | rank agreement per view (median) | counted-best is fastest (% of views) | time lost by "
              "picking the counted-best (95 % CI) | views lost beyond noise | best single by count | best single by time |",
              "|---|---|---:|---:|---|---:|---|---|"]
    for unit, s in scores.items():
        for scope in ("all", *W.SPLITS):
            v = s.get(scope)
            if not v:
                continue
            ci = v["time_lost_ci_pct"]
            lines.append(f"| {unit} | {scope} ({v['views']}) | {f(v['spearman_median'], 3)} | "
                         f"{pct(v['counted_best_is_fastest_share'])} | {f(v['time_lost_by_counted_pick_pct'], 2)} % "
                         f"({f(ci[0], 2)} to {f(ci[1], 2)}) | {pct(v['views_lost_beyond_noise_share'])} % | "
                         f"{v['best_single_counted']} | {v['best_single_time']} |")
    lines += ["", "## Finding: is there time headroom for a per-view choice? (reported, not gated)", "",
              "Ratios against the one fastest structure; below 1 is faster. The counted column is the gates' own "
              "ceiling. The measured column is split-half (picked on the even rounds, paid on the odd rounds), so "
              "noise is not read as headroom.", "",
              "| unit | views | counted: per-view best / best single | measured: per-view fastest / fastest single "
              "(95 % CI) | counted-best per view, in measured time / fastest single (95 % CI) |",
              "|---|---|---:|---|---|"]
    for unit, s in scores.items():
        for scope in ("all", *W.SPLITS):
            v = s.get(scope)
            if not v:
                continue
            lines.append(f"| {unit} | {scope} ({v['views']}) | {f(v['counted_oracle_ratio'])} | "
                         f"{f(v['time_oracle_ratio_split_half'])} ({f(v['time_oracle_ci'][0])} - {f(v['time_oracle_ci'][1])}) | "
                         f"{f(v['counted_pick_time_ratio'])} ({f(v['counted_pick_time_ci'][0])} - "
                         f"{f(v['counted_pick_time_ci'][1])}) |")
    lines += ["", "## The price of one counted unit, per structure (all views of the unit)", "",
              "Nanoseconds per composite unit: median over the views (5th - 95th percentile). One price per structure "
              "is what idea 55 used; a wide range, or prices that differ between structures, is why a count is not a "
              "time.", "",
              "| unit | structure | ns per ray | counted per ray | ns per counted unit | idea 55's price (bunny) | "
              "fastest on (% of views) | counted-best on (% of views) |", "|---|---|---:|---:|---|---:|---:|---:|"]
    for unit, s in scores.items():
        v = s.get("all")
        if not v:
            continue
        for m, r in v["per_member"].items():
            ref = f(prices[m], 2) if m in prices else "n/a"
            lines.append(f"| {unit} | {m} | {f(r['ns_per_ray_pooled'], 1)} | {f(r['composite_per_ray_pooled'], 1)} | "
                         f"{f(r['ns_per_composite_unit_median'], 2)} ({f(r['ns_per_composite_unit_p05'], 2)} - "
                         f"{f(r['ns_per_composite_unit_p95'], 2)}) | {ref} | {pct(r['fastest_share'])} | "
                         f"{pct(r['counted_best_share'])} |")
        op = v["op_prices"]
        lines.append(f"| {unit} | fitted | | | node test {f(op['ns_per_node_test'], 2)} ns, triangle test "
                     f"{f(op['ns_per_tri_test'], 2)} ns: ratio {f(op['tri_over_node'], 2)} (the gates use "
                     f"{float(CFG['ci']) / float(CFG['ct']):g}), R2 {f(op['r2'], 3)} | | | |")
    lines += ["", "## Reading per unit", ""]
    lines += [f"- **{unit}**: {W.reading(s, float(CFG['headroom_min_gain']))}." for unit, s in scores.items()]
    not_timed = next((s["not_timed"] for s in scores.values() if s.get("not_timed")), [])
    lines += ["", "## Not timed", ""] + ([f"- `{n['name']}`: {n['reason']}" for n in not_timed] or ["- none"])
    if estimate:
        lines += ["", "## Estimate", "", "- " + estimate_line(estimate)]
    lines += ["", "## What this does not say", "",
              "- The timed walk is the common counted kernel with its counters compiled out (trees) and the counted "
              "DDA (uniform grid): the walk the selection ideas count. It is not a library's native traversal "
              "(tinybvh's or madmann91's own code may be faster than the common kernel).",
              "- CPU, one thread, one laptop; closest-hit rays of one 64 x 64 grid per view, warm caches.",
              "- A PASS says the timing is usable (all structures timed, hits equal, A/A within the limit). It is not "
              "a win of any structure or idea.",
              "- octree and kdtree are not timed: the engine has no counted form for them, so the selection ideas "
              "never counted them either.",
              "- Quick runs time a few views with few rounds: wiring and the estimate only, never a verdict.", ""]
    return lines


# -- stages ---------------------------------------------------------------------------------------

def build_stage() -> Stage:
    def fn(ctx: Context):
        S.require_binary("nosp_datagen.exe", "nosp_datagen (pose generator)")
        proc = fc.run([IDEA / "cpp" / "build_tool.bat"], log=ctx.stage_dir / "build_tool.log", ok_codes=(0, 2))
        if proc.returncode == 2:
            tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()
            raise Incomplete(f"cpp/build_tool.bat: toolchain missing: {tail[-1] if tail else 'no message'}")
        if not TOOL.is_file():
            raise Incomplete(f"{TOOL.name} was not produced by cpp/build_tool.bat")
        problems = pin_problems(CFG["pins"], CFG["tool_sha256"])
        have = fc.sha256_file(TOOL)
        if CFG["tool_sha256"] and have != CFG["tool_sha256"]:
            problems.append(f"tool_sha256: the built tool is {have}; re-pin configs/{CONFIG_NAME}")
        if problems:
            raise Incomplete(f"pins (configs/{CONFIG_NAME}): " + "; ".join(problems))
        fc.run([TOOL, "selfcheck"], log=ctx.stage_dir / "selfcheck.log")
        return {"tool": TOOL.relative_to(fc.REPO).as_posix(), "tool_sha256": have}
    return Stage("build", fn, "cpp/build_tool.bat, the pins, the tool's selfcheck")


def poses_stage() -> Stage:
    def fn(ctx: Context):
        gen = S.require_binary("nosp_datagen.exe", "nosp_datagen (pose generator)")
        directions, shells = int(ctx.p["directions"]), ctx.p["shells"]
        want = directions * len(shells.split(","))
        out: Dict[str, Any] = {}
        for mesh in dict.fromkeys(u["mesh"] for u in ctx.p["units"]):
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            poses = folder / "poses.csv"
            fc.run([gen, "--dump-poses", poses, *mesh_args(mesh), "--views", str(directions), "--radius-scales", shells,
                    "--seed", str(int(ctx.p["datagen_seed"]))], log=folder / "dump_poses.log")
            if not poses.is_file():
                raise fc.StepFailed(f"nosp_datagen wrote no pose list at {poses}")
            ids, dirs = W.read_pose_directions(poses)
            if len(ids) != want:
                raise fc.StepFailed(f"{mesh}: pose list has {len(ids)} poses, expected {want}")
            chosen = W.choose_views(ids, dirs, int(ctx.p["views_per_split"]))
            empty = [s for s, v in chosen.items() if not v]
            if empty and ctx.mode == "full":
                raise fc.StepFailed(f"{mesh}: no held-out view in {empty}")
            views_file = folder / "views.txt"
            views_file.write_text(W.views_file_text(chosen), encoding="utf-8")
            total = len(views_file.read_text(encoding="utf-8").split())
            print(f"  {mesh}: {total} views to time " + ", ".join(f"{s} {len(v)}" for s, v in chosen.items()))
            out[mesh] = {"poses": poses.relative_to(ctx.root).as_posix(),
                         "views_file": views_file.relative_to(ctx.root).as_posix(), "chosen": chosen, "views": total}
        return {"poses": out}
    return Stage("poses", fn, "nosp_datagen --dump-poses per mesh; the held-out views of both folds, thinned")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        if ctx.mode != "full":
            print("  estimate: network rows 0 (no network, nothing learned); quick run: no estimate")
            return {"estimate": None}
        quick_root = fc.output_root(IDEA, "quick")
        state = quick_root / "state.json"
        if not state.is_file():
            raise Incomplete("BLOCKED: run run_all.bat --quick first; the estimate needs its measured seconds")
        stages = json.loads(state.read_text(encoding="utf-8")).get("stages", {})
        quick = (stages.get("measure", {}).get("outputs") or {}).get("measured")
        if not quick:
            raise Incomplete("BLOCKED: the quick run has no measure stage; run run_all.bat --quick first")
        full = {u["unit"]: {"views": ctx.out["poses"][u["mesh"]]["views"], "warmup": int(ctx.p["warmup"]),
                            "repeats": int(ctx.p["repeats"])} for u in ctx.p["units"]}
        est = W.estimate_seconds(quick, full)
        print("  " + estimate_line(est))
        if est["total_seconds"] is None:
            raise Incomplete("BLOCKED: the quick run did not time " + ", ".join(est["units_without_estimate"]))
        budget = float(CFG["budget_hours"])
        if est["total_seconds"] > budget * 3600.0:
            raise Incomplete(f"BLOCKED: the estimate {est['total_seconds'] / 3600.0:.2f} h is over the budget {budget:g} h "
                             f"(configs/{CONFIG_NAME} budget_hours, views_per_split, repeats)")
        ctx.metrics["estimate_seconds"] = round(float(est["total_seconds"]), 1)
        return {"estimate": est}
    return Stage("estimate", fn, "the quick run's measured seconds scaled to this run; over the budget is INCOMPLETE")


def measure_stage() -> Stage:
    def fn(ctx: Context):
        measured: Dict[str, Any] = {}
        for u in ctx.p["units"]:
            unit, mesh = u["unit"], u["mesh"]
            info = ctx.out["poses"][mesh]
            folder = ctx.stage_dir / unit_dir(unit)
            folder.mkdir(parents=True, exist_ok=True)
            fc.run(measure_args(ctx.root / info["poses"], ctx.root / info["views_file"], folder, mesh, u["config"], ctx.p),
                   log=folder / "tool.log")
            meta_path = folder / "walk_meta.json"
            if not meta_path.is_file():
                raise fc.StepFailed(f"{unit}: the tool wrote no walk_meta.json")
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if not meta.get("pinned"):
                raise Incomplete(f"{unit}: the tool could not pin its thread to any core it may use; the timing is not kept")
            # The core actually used: the tool moves to the lowest allowed core when the configured one is outside
            # the process's allowed cores (under the run queue: 4 and 5).
            measured[unit] = {"dir": folder.relative_to(ctx.root).as_posix(), "mesh": mesh, "config": u["config"],
                              "core_used": int(meta["core"]), "config_core": int(meta.get("config_core", meta["core"])),
                              "views": int(meta["views"]), "structures": len(meta["timed"]),
                              "warmup": int(meta["warmup"]), "repeats": int(meta["repeats"]),
                              "measure_seconds": float(meta["measure_seconds"]),
                              "build_seconds": float(meta["build_seconds"])}
            ctx.metrics[f"measure_seconds_{unit_dir(unit)}"] = round(float(meta["measure_seconds"]), 1)
        return {"measured": measured}
    return Stage("measure", fn, "per unit: counted operations and measured ns per ray, every structure, every view")


def score_stage() -> Stage:
    def fn(ctx: Context):
        scores: Dict[str, Any] = {}
        rows: List[List[str]] = []
        for unit, info in ctx.out["measured"].items():
            table = W.read_walk(ctx.root / info["dir"])
            chosen = ctx.out["poses"][info["mesh"]]["chosen"]
            score = W.score_unit(table, chosen, MEMBERS, int(CFG["resamples"]), int(CFG["bootstrap_seed"]))
            scores[unit] = score
            rows += table_rows(unit, score)
            key = unit_dir(unit)
            for c in GATE_SPEC.criteria:
                ctx.metrics[f"{c.metric}_{key}"] = round(float(score[c.metric]), 9)
            if score.get("all"):
                ctx.metrics[f"counted_best_is_fastest_share_{key}"] = round(score["all"]["counted_best_is_fastest_share"], 6)
                ctx.metrics[f"time_oracle_ratio_split_half_{key}"] = round(score["all"]["time_oracle_ratio_split_half"], 6)
        with open(ctx.stage_dir / "walk_table.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["unit", "views", "structure", "counted_per_ray", "ns_per_ray", "ns_per_counted_unit_median",
                        "ns_per_counted_unit_p05", "ns_per_counted_unit_p95", "counted_best_share", "fastest_share",
                        "across_views_pearson"])
            w.writerows(rows)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        return {"scores": path.relative_to(ctx.root).as_posix(),
                "walk_table": (ctx.stage_dir / "walk_table.csv").relative_to(ctx.root).as_posix()}
    return Stage("score", fn, "A/A control, correlation, counted-best against fastest, time headroom; walk_table.csv")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
        result = GATE_SPEC.evaluate([gate_row(u, s) for u, s in scores.items()], expected=len(ctx.p["units"]))
        lines = summary_lines(ctx.mode, scores, reference_prices(), ctx.out.get("estimate"))
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:16]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md and the PASS/FAIL decision (GateSpec: a measurement check)")


PARAMS = Params(
    common=dict(config=CFG, units=UNITS, shells=CFG["shells"], datagen_seed=int(CFG["datagen_seed"]),
                warmup=int(CFG["warmup"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"]]}),
    full=dict(directions=int(CFG["directions"]), rays=int(CFG["rays"]), views_per_split=int(CFG["views_per_split"]),
              repeats=int(CFG["repeats"]), views=2 * int(CFG["views_per_split"]), seeds=1),
    # Quick: every unit (the estimate needs each one's seconds), few views, few rounds. Never a verdict.
    quick=dict(directions=int(QUICK["directions"]), rays=int(QUICK["rays"]), views_per_split=int(QUICK["views_per_split"]),
               repeats=int(QUICK["repeats"]), views=2 * int(QUICK["views_per_split"])),
)

STAGES = [build_stage(), poses_stage(), estimate_stage(), measure_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["measure"]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    PIPE.main()
