"""
Idea 239 (owner request 2026-11-30): a fair re-time of idea 145's headline. Idea 145 timed its bucket table against the
faster of two LIVE occlusion cullers, each waiting on its own query inside the frame. A fairer live baseline draws the
groups the live culler found visible on the PREVIOUS view (its depth pre-pass, one multi-draw, no query). This flow times
that arm (live_prev) next to idea 145's two live cullers and idea 145's deciding table arm, on idea 145's tool at its pin,
on the three meshes T100k_1, T250k_1, T500k_1, all 108 views, with idea 145's warmup, repeats, draws and seeds.

Nothing of idea 145 is edited or re-run: its scripts are imported (its tool, its frame cost, its faster-live rule, its
bootstrap and A/A helpers, its source stage), its full-run outputs are read and pinned. The new rules are in
scripts/fair_live_core.py. Plan: playground/239_table_vs_fair_live/README.md.

    source      the pins, idea 145's recorded inputs (its source stage, read, not re-run), the power plan noted
    masks       per mesh: the table mask cut to this run's views, the live culler's visible sets, live_prev (row k = the
                visible set of view k-1, row 0 = its own row), the tool's file format (views x G uint8, 1 = draw)
    holes       per mesh: groups visible on a view that the previous view's set lacks (reported only, never a criterion)
    timing      per mesh: the tool with live, live16, live_prev and the table arm; header and rows checked
    summary     per mesh: the headline ratios with 95 % ranges, the A/A control, time by part, the validity gate (GateSpec)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground / "145_table_vs_live_occlusion" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import table_live_core as T  # noqa: E402  (idea 145's frame cost, faster live rule, percent wording)
import flow_common as fc  # type: ignore # noqa: E402
import fair_live_core as FL  # noqa: E402  (this idea's arms, gate, live_prev and holes)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "table_vs_live_fair.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import another idea's flow under a private name (each idea's flow is called run_flow)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


# Idea 145's flow: its tool wiring, draw.csv reader, source stage, and (through it) ideas 101, 95, 93, 92, 87, 56, 73.
F145 = _load("idea145_flow_for239", CFG["idea145_flow"])
G, P, K, BAR, MS, CFG95 = F145.G, F145.P, F145.K, F145.BAR, F145.MS, F145.CFG95
guarded = F145.guarded
TOOL = fc.REPO / CFG["tool"]


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = sorted(rel for rel, want in pins.items() if not want)
    if unpinned:
        raise Incomplete("not pinned yet (configs/table_vs_live_fair.json): " + ", ".join(unpinned[:5]))
    problems = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} changed")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems[:8]))


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _power_plan() -> str:
    """The active Windows power scheme, recorded (the ASUS performance mode is not read here)."""
    try:
        proc = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"unknown ({exc})"
    return (proc.stdout or proc.stderr or "").strip() or "unknown (powercfg printed nothing)"


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _us(v: Any) -> str:
    return f"{float(v) / 1000.0:.1f}" if np.isfinite(float(v)) else "n/a"


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check(CFG["pins"])
        src = F145.source_stage().fn(ctx)  # idea 145's source: its recorded inputs of ideas 101, 132, 100, read
        meshes = src["meshes"]
        scores = json.loads((fc.REPO / CFG["idea145_scores"]).read_text(encoding="utf-8"))
        stored: Dict[str, float] = {}
        for m in ctx.p["mesh_names"]:
            stored[m] = float(scores["units"][meshes[m]["tier"]]["gate"]["per_mesh"][m])
        plan = _power_plan()
        print(f"  power plan: {plan.splitlines()[0] if plan else 'unknown'}")
        print(f"  idea 145's stored worst-seed ratios: " + ", ".join(f"{m} {_f(v)}" for m, v in stored.items()))
        return {"meshes": {m: meshes[m] for m in ctx.p["mesh_names"]}, "order": list(ctx.p["mesh_names"]),
                "recorded": src["recorded"], "stored_145": stored, "power_plan": plan}
    return Stage("source", guarded(fn), "the pins, then idea 145's recorded inputs read (not re-run), power plan noted")


def masks_stage() -> Stage:
    def fn(ctx: Context):
        root = fc.REPO / CFG["idea145_root"]
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            n_all, n = int(info["all_views"]), len(info["views"])
            views = [int(v) for v in info["views"]]
            stored_rows = [int(v) for v in (root / "04_timing" / m / "view_rows.txt").read_text(encoding="utf-8").split()]
            if len(stored_rows) != n_all or stored_rows[:n] != views:
                raise fc.StepFailed(f"{m}: idea 145's view rows differ from the views of this run")
            vis_raw = np.fromfile(root / "04_timing" / m / "run_visible_live.bin", np.uint8)
            groups = FL.groups_of(vis_raw.size, n_all)
            visible = np.ascontiguousarray(FL.check_bits(vis_raw, n_all, groups)[:n])
            table_raw = np.fromfile(root / "03_masks" / m / f"table_seed{int(CFG['deciding_seed'][m])}.bin", np.uint8)
            table = np.ascontiguousarray(FL.check_bits(table_raw, n_all, groups)[:n])
            prev = np.ascontiguousarray(FL.previous_view_mask(visible))
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            paths = {"live_visible": folder / "live_visible.bin", "live_prev": folder / "live_prev.bin",
                     "table": folder / "table.bin"}
            visible.tofile(paths["live_visible"])
            prev.tofile(paths["live_prev"])
            table.tofile(paths["table"])
            out[m] = {"groups": int(groups), "views": int(n), **{k: _rel(ctx, p) for k, p in paths.items()},
                      "visible_share": float(visible.mean()), "table_share": float(table.mean()),
                      "live_prev_share": float(prev.mean()),
                      "empty_prev_views": int(np.count_nonzero(prev.sum(axis=1) == 0))}
            print(f"  {m}: {n} views x {groups} groups; live visible {100.0 * out[m]['visible_share']:.1f} %, "
                  f"live_prev {100.0 * out[m]['live_prev_share']:.1f} %, table {100.0 * out[m]['table_share']:.1f} % "
                  f"of groups; views with an empty live_prev set: {out[m]['empty_prev_views']}")
        return {"masks": out}
    return Stage("masks", guarded(fn), "live_prev mask files from the stored visible sets; the table mask cut to the run's views")


def holes_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            mk = ctx.out["masks"][m]
            visible = FL.check_bits(np.fromfile(ctx.root / mk["live_visible"], np.uint8), mk["views"], mk["groups"])
            holes = FL.holes_per_view(visible)
            seen = visible.sum(axis=1)
            out[m] = {"per_view": holes.tolist(), "mean_per_view": float(holes.mean()), "max_per_view": int(holes.max()),
                      "views_with_holes": int(np.count_nonzero(holes)), "mean_visible_per_view": float(seen.mean()),
                      "share_of_visible": float(holes.mean() / max(float(seen.mean()), 1e-12))}
            print(f"  {m}: holes of live_prev per view: mean {out[m]['mean_per_view']:.3f}, max {out[m]['max_per_view']} "
                  f"(reported only)")
        path = ctx.stage_dir / "holes.json"
        path.write_text(json.dumps(out, indent=1), encoding="utf-8")
        return {"holes": out, "holes_file": _rel(ctx, path)}
    return Stage("holes", guarded(fn), "groups visible on a view that the previous view lacks: reported only")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        MS.bind(fc.REPO / CFG["source"]["idea95_root"], ctx.out["recorded"])
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built (idea 145's cpp/build_tool.bat)")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        fc.run([TOOL, "--self-check"], log=ctx.stage_dir / "self_check.log")
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info, mk = ctx.out["meshes"][m], ctx.out["masks"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = folder / "view_rows.txt"
            rows_file.write_text("".join(f"{int(v)}\n" for v in info["views"]), encoding="utf-8")
            prefix = folder / "run"
            arms: List[str] = []
            for token in FL.LIVE_TOKENS:
                arms += ["--arm", token]
            arms += ["--arm", f"{FL.PREV}=mask:{ctx.root / mk['live_prev']}"]
            arms += ["--arm", f"{FL.TABLE}=mask:{ctx.root / mk['table']}"]
            args = [TOOL, "--mode", "draw", *info["mesh_args"], "--max-group", str(int(CFG95["max_group"])),
                    "--poses", str(MS.measured_dir(m) / "poses.csv"), "--view-rows", str(rows_file),
                    "--out", str(prefix), "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])),
                    "--fovy", F145._num(info["fovy"]), "--warmup", str(int(CFG["warmup"])),
                    "--repeats", str(int(ctx.p["repeats"])), "--draws", str(int(CFG["draws"])),
                    "--live-draws", str(int(CFG["live_draws"])), "--order-seed", str(int(CFG["order_seed"])), *arms]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            draw_path = Path(f"{prefix}_draw.csv")
            if not draw_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {draw_path.name} (exit {proc.returncode})")
            header, rows = F145.read_draw_csv(draw_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{m}: {problem}; the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{m}: draw.csv header: " + "; ".join(problems))
            if str(header.get("groups", "")) != str(mk["groups"]):
                raise fc.StepFailed(f"{m}: the tool has {header.get('groups')} groups, the masks have {mk['groups']}")
            skipped = set(F145._skipped(header))
            views = [v for v in info["views"] if v not in skipped]
            G.check_rows(rows, views, list(FL.ARMS))
            timed[m] = {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "header": dict(header),
                        "skipped": sorted(skipped)}
            print(f"  {m}: timed on {len(views)} views ({len(skipped)} skipped), arms {', '.join(FL.ARMS)}")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool with live, live16, live_prev and the table arm, all views; "
                                        "header and rows checked")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        level = BAR.CI_LEVEL
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        seed = None
        per_mesh: Dict[str, Any] = {}
        gate_rows: List[Dict[str, Any]] = []
        problems: List[str] = []
        for m in ctx.out["order"]:
            info, timed, mk = ctx.out["meshes"][m], ctx.out["timed"][m], ctx.out["masks"][m]
            seed = str(int(CFG["deciding_seed"][m]))
            _, rows = F145.read_draw_csv(ctx.root / timed["draw"])
            skipped = set(timed["skipped"])
            keep_idx = [i for i, v in enumerate(info["views"]) if v not in skipped]
            views = [info["views"][i] for i in keep_idx]
            vset = set(views)
            dirs = np.asarray([info["direction_id"][i] for i in keep_idx], np.int64)
            ids = np.asarray(sorted(set(dirs.tolist())), np.int64)
            draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
            costs: Dict[str, np.ndarray] = {}
            for arm in FL.ARMS:
                decision = float(info["seeds"][seed]["lookup_ns"]) if arm == FL.TABLE else 0.0
                costs[arm] = T.frame_cost(G.series(rows, arm, views, "median_ns"), G.series(rows, arm, views, "cpu_ns"),
                                          decision, arm)
            sums = {a: P.direction_sums(costs[a], dirs, ids) for a in FL.ARMS}
            base = T.faster_live({FL.LIVE: sums[FL.LIVE], FL.LIVE16: sums[FL.LIVE16]})
            control = P.pooled_control({m: sums["full_b"]}, {m: sums["full"]}, draws, level, limit, half)
            vs_fast = P.pooled_median_ci({m: [sums[FL.TABLE]]}, {m: sums[base]}, draws, level)
            vs_prev = P.pooled_median_ci({m: [sums[FL.TABLE]]}, {m: sums[FL.PREV]}, draws, level)
            prev_fast = P.pooled_median_ci({m: [sums[FL.PREV]]}, {m: sums[base]}, draws, level)
            parts: Dict[str, Any] = {}
            for arm in FL.ARMS:
                sel = [r for r in rows if r["arm"] == arm and r["view"] in vset]
                parts[arm] = {
                    "gpu_ns": float(np.mean([r["median_ns"] for r in sel])),
                    "cpu_ns": float(np.mean([r["cpu_ns"] for r in sel])),
                    "decision_ns": float(info["seeds"][seed]["lookup_ns"]) if arm == FL.TABLE else 0.0,
                    "frame_ns": float(np.mean(costs[arm])),
                    "queries_per_view": float(np.mean([r["queries"] for r in sel])),
                    "groups_drawn_share": float(np.mean([r["visible_groups"] for r in sel])) / max(mk["groups"], 1)}
            per_mesh[m] = {
                "tier": info["tier"], "triangles": info["triangles"], "groups": mk["groups"], "views": len(views),
                "directions": int(len(ids)), "faster_live": base,
                "table_vs_faster_live": vs_fast, "table_vs_live_prev": vs_prev, "live_prev_vs_faster_live": prev_fast,
                "stored_145_worst_seed": ctx.out["stored_145"][m], "aa": control, "parts": parts,
                "holes": ctx.out["holes"][m], "skipped_rows": sorted(skipped)}
            gate_rows.append({"unit": m, "aa_abs_dev": float(abs(control["median"] - 1.0)),
                              "aa_half_width": float(control["half_width"])})
            ctx.metrics[f"table_vs_faster_live_{m}"] = round(float(vs_fast["median"]), 9)
            ctx.metrics[f"table_vs_live_prev_{m}"] = round(float(vs_prev["median"]), 9)
            ctx.metrics[f"live_prev_vs_faster_live_{m}"] = round(float(prev_fast["median"]), 9)
            print(f"  {m}: table / faster live ({base}) {_f(vs_fast['median'])}; table / live_prev {_f(vs_prev['median'])}; "
                  f"live_prev / faster live {_f(prev_fast['median'])}; A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{m}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        scores_path = ctx.stage_dir / "scores.json"
        scores_path.write_text(json.dumps({"per_mesh": per_mesh}, indent=1, default=float), encoding="utf-8")

        result = FL.GATE_SPEC.evaluate(gate_rows, expected=int(ctx.p["expected_units"]))
        meshes = list(per_mesh)
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {FL.GATE}", "", FL.DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} meshes pass the validity gate "
                 f"({result.detail}).", "",
                 "## Headline per mesh (a ratio below 1 means the table is faster; 95 % range over the view directions)", "",
                 "| mesh | tier | table / faster live (145's headline, reproduced) | 145 stored (worst seed) | "
                 "table / live_prev (fair headline) | live_prev / faster live | holes of live_prev per view (mean, max) | A/A |",
                 "|---|---|---:|---:|---:|---:|---:|---:|"]
        for m in meshes:
            s = per_mesh[m]
            a, b, c = s["table_vs_faster_live"], s["table_vs_live_prev"], s["live_prev_vs_faster_live"]
            lines.append(
                f"| {m} | {s['tier']} | {_f(a['median'])} [{_f(a['ci_lower'])}, {_f(a['ci_upper'])}] | "
                f"{_f(s['stored_145_worst_seed'])} | {_f(b['median'])} [{_f(b['ci_lower'])}, {_f(b['ci_upper'])}] | "
                f"{_f(c['median'])} [{_f(c['ci_lower'])}, {_f(c['ci_upper'])}] | "
                f"{s['holes']['mean_per_view']:.3f}, {s['holes']['max_per_view']} | "
                f"{_f(s['aa']['median'])}, {100.0 * s['aa']['half_width']:.3f} % |")
        lines += ["", "## How much the headline shrinks", ""]
        for m in meshes:
            s = per_mesh[m]
            old, new = s["table_vs_faster_live"]["median"], s["table_vs_live_prev"]["median"]
            lines.append(f"- {m}: against the faster live culler the table saves {100.0 * (1.0 - old):.1f} % of the frame "
                         f"time (ratio {_f(old)}, {T.pct_faster(old)}); against the fair live_prev it saves "
                         f"{100.0 * (1.0 - new):.1f} % (ratio {_f(new)}, {T.pct_faster(new)}). The saving shrinks by "
                         f"{100.0 * (old - new):.1f} percentage points of the baseline's frame time.")
        lines += ["", "## Time by part (microseconds per draw iteration, mean over the views)", "",
                  "| mesh | arm | GPU | CPU | decision | frame (max of GPU and CPU, plus decision) | queries per view | "
                  "groups drawn |", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for m in meshes:
            for arm in FL.ARMS:
                p = per_mesh[m]["parts"][arm]
                lines.append(f"| {m} | {arm} | {_us(p['gpu_ns'])} | {_us(p['cpu_ns'])} | {_us(p['decision_ns'])} | "
                             f"{_us(p['frame_ns'])} | {p['queries_per_view']:.0f} | {100.0 * p['groups_drawn_share']:.1f} % |")
        lines += ["", "## Holes of live_prev (reported only, never a criterion)", "",
                  "| mesh | mean per view | max | views with holes | mean groups visible per view | share of visible |",
                  "|---|---:|---:|---:|---:|---:|"]
        for m in meshes:
            h = per_mesh[m]["holes"]
            lines.append(f"| {m} | {h['mean_per_view']:.3f} | {h['max_per_view']} | {h['views_with_holes']} | "
                         f"{h['mean_visible_per_view']:.1f} | {100.0 * h['share_of_visible']:.2f} % |")
        lines += ["", "## What this does not say", "",
                  "- Frame cost is max(GPU, CPU) per draw of one isolated view on one mesh, hot caches; not a game frame.",
                  "- Draw ranges of the live cullers' pre-pass and of live_prev, and of the table's mask, are built before "
                  "the timed region (the tool's rule). The table is charged its recorded lookup time; live_prev and the "
                  "live cullers are charged no decision time, although a real live_prev frame must build its ranges from "
                  "the previous result. That omission favours live_prev and is stated, not corrected.",
                  "- The A/A limit is idea 145's (0.25 % of 1, half-width 0.5 %), not 1.5 %.",
                  "- Only winner 145's deciding seed (1337) is timed for the table; it is the worst seed of the stored run on all "
                  "three meshes, so the reproduced headline is 145's worst-seed headline.",
                  "- The stored 145 ratios are the full run's worst-seed values on 108 views of the same meshes.",
                  "- Quick runs use one mesh and a few views: wiring only, never a verdict.",
                  "- One laptop and GPU model (RTX 3080 Laptop). Power plan recorded in the source stage.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:9]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=FL.DECLARED)
    return Stage("summary", guarded(fn), "per mesh: the headline ratios with 95 % ranges, the A/A control, time by part, "
                                         "gate_summary.md and the validity gate (GateSpec, one row per mesh)")


PARAMS = Params(
    common=dict(config=CFG, warmup=int(CFG["warmup"]), pinned_sha256=dict(CFG["pins"])),
    # Full: the three meshes, deciding seed only for the table arm, every held-out far cap view, 20 timed rounds.
    full=dict(mesh_names=list(CFG["meshes"]), expected_units=FL.UNITS_EXPECTED, seeds=list(CFG["seeds"]),
              repeats=int(CFG["repeats"]), views=0),
    # Quick: one mesh, one seed, a few views, 3 timed rounds. Wiring only, never a verdict.
    quick=dict(mesh_names=[CFG["quick_mesh"]], expected_units=1, seeds=list(CFG["quick_seeds"]),
               repeats=int(CFG["quick_repeats"]), views=int(CFG["quick_views"])),
)

STAGES = [source_stage(), masks_stage(), holes_stage(), timing_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=FL.GATE, params=PARAMS, stages=STAGES, gate_spec=FL.GATE_SPEC, timed_stages=["timing"])

if __name__ == "__main__":
    PIPE.main()
