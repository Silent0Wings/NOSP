"""
Idea 145 (owner request 2026-11-17): does idea 132's bucket table, a precomputed strip of the hidden groups read each frame,
beat LIVE occlusion culling, both with the GPU's hardware back-face culling, on the whole frame? Idea 132 never tested this
(its baseline was the every-frame network, without live occlusion culling).

Per size tier, on idea 96's 9 merged meshes and its held-out far cap views: the frame cost (max(GPU, CPU) per draw, every
draw starting with a depth clear) of the table arm (132's any-view-keeps group mask for the view, merged ranges of one
resident buffer, one multi-draw, plus 132's recorded lookup time) against the faster of two live culler arms (a depth
pre-pass of the previous view's visible groups, one box query per group or per 16 groups, each drawn under conditional
rendering). Plan: .ignore/implementation/plan_table_vs_live_occlusion.md.

How the reuse works. Idea 101's flow is loaded by path under a private name (it loads idea 96's, 95's, 93's, 92's chain);
nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G), idea 93's pooled_core (P), idea 56's
bootstrap draws (K), idea 73's CI constants (BAR), idea 95's mesh source (MS) and draw geometry (CFG95). Recorded outputs
read, never re-run: idea 101's full source stage (meshes, rows, directions, tiers), idea 132's full bucket masks and its
measure.json (lookup time, holes), idea 100's full network masks and inference times. All pinned.

    source      the pins, then the recorded outputs of ideas 101, 132 and 100, read
    tool        idea 145's tool at its pin, then --self-check
    masks       per mesh and seed: 132's bucket mask and 100's network mask as the tool's keep files (1 = draw the group)
    timing      per mesh: the tool with full, full_b, live, live16, table_seed<S>, net_seed<S>; header and rows checked
    score       per tier: the pooled A/A control and the pooled worst-seed table / faster-live ratio with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import table_live_core as T  # noqa: E402  (this idea's gate, arms, frame cost and mask conversion)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "table_vs_live.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import another idea's file under a private name (each idea's flow is called run_flow)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F101 = _load("idea101_flow_for145", CFG["idea101_flow"])
G, P, K, BAR, Z, MS, CFG95 = F101.G, F101.P, F101.K, F101.BAR, F101.Z, F101.MS, F101.CFG95
guarded = F101.guarded

GATE, DECLARED, GATE_SPEC = T.GATE, T.DECLARED, T.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
SRC = CFG["source"]


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.9g}"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _state(root: str) -> Dict[str, Any]:
    return json.loads((fc.REPO / root / "state.json").read_text(encoding="utf-8"))["stages"]


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = sorted(rel for rel, want in pins.items() if not want)
    if unpinned:
        raise Incomplete("not pinned yet (configs/table_vs_live.json): " + ", ".join(unpinned[:5]))
    problems = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} changed")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems[:8]))


def read_draw_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_draw.csv of the tool: (header, typed rows) with the columns of table_live_core.DRAW_COLUMNS."""
    with open(path, encoding="utf-8", newline="") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != T.DRAW_COLUMNS:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(T.DRAW_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    try:
        for r in reader:
            rows.append({"view": int(r["view"]), "arm": r["arm"], "kept_triangles": int(r["kept_triangles"]),
                         "median_ns": float(r["median_ns"]), "cpu_ns": float(r["cpu_ns"]),
                         "queries": int(r["queries"]), "visible_groups": int(r["visible_groups"])})
    except (KeyError, ValueError) as exc:
        raise fc.StepFailed(f"{path}: a row does not parse ({exc})") from exc
    return header, rows


def _skipped(header: Dict[str, str]) -> List[int]:
    text = header.get("skipped_rows", "").strip()
    return [int(v) for v in text.split(",") if v.strip()]


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check(CFG["pins"])
        st101, st100 = _state(SRC["idea101_root"]), _state(SRC["idea100_root"])
        src101 = st101["source"]["outputs"]
        measure132 = json.loads((fc.REPO / SRC["idea132_root"] / "08_measure" / "measure.json").read_text(encoding="utf-8"))
        masks100 = st100["masks"]["outputs"]["masks"]
        meshes: Dict[str, Any] = {}
        for m in ctx.p["mesh_names"]:
            e = src101["meshes"][m]
            n = int(ctx.p["views"]) or len(e["cap_far_rows"])  # 0 = every held-out view (full run)
            cap = [int(v) for v in e["cap_far_rows"]][:n]
            dirs = [int(v) for v in e["direction_id"]][:n]
            seeds: Dict[str, Any] = {}
            for s in ctx.p["seeds"]:
                unit = f"idea100/{m}/seed{int(s)}"
                if unit not in measure132:
                    raise Incomplete(f"idea 132's measure.json has no unit {unit}")
                rec = measure132[unit]
                folder = Path(SRC["idea132_root"]) / "08_measure" / f"idea100__{m}__seed{int(s)}" / "host_tool"
                rows132 = [int(v) for v in (fc.REPO / folder / "timed" / "view_rows.txt").read_text().split()]
                if rows132[: len(cap)] != cap:
                    raise fc.StepFailed(f"{m} seed {s}: idea 132's view rows differ from idea 101's cap_far_rows")
                net = masks100[m][str(int(s))]
                seeds[str(int(s))] = {
                    "bucket_viewmask": (folder / "bucket_viewmask.bin").as_posix(),
                    "net_viewmask": f"{SRC['idea100_root']}/{net['viewmask']}",
                    "lookup_ns": float(rec["decision_ns_per_frame"]),
                    "holes_per_view": float(rec["holes_per_view_bucket"]),
                    "net_inference_ns": 1000.0 * float(net["inference_us_median"]),
                    "net_hole_share": float(net["hole_share_pooled"])}
            meshes[m] = {"tier": e["tier"], "triangles": int(e["triangles"]), "fovy": float(e["fovy"]),
                         "mesh_args": [str(a) for a in e["mesh_args"]], "views": cap, "direction_id": dirs,
                         "all_views": len(e["cap_far_rows"]), "seeds": seeds}
        print(f"  ideas 101, 132 and 100 read: {len(meshes)} mesh(es), {ctx.p['views'] or 'all'} views each")
        return {"meshes": meshes, "order": list(ctx.p["mesh_names"]), "recorded": src101["recorded"]}
    return Stage("source", guarded(fn), "the pins, then ideas 101's, 132's and 100's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/145_table_vs_live_occlusion/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/table_vs_live.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 145's tool at its pin, then its --self-check")


def masks_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            n_all, n = int(info["all_views"]), len(info["views"])
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            out[m] = {}
            groups = None
            for s, rec in info["seeds"].items():
                files = {}
                for kind, key in (("table", "bucket_viewmask"), ("net", "net_viewmask")):
                    raw = np.fromfile(fc.REPO / rec[key], np.uint8)
                    if raw.size % n_all:
                        raise fc.StepFailed(f"{rec[key]}: {raw.size} bytes is not {n_all} views x groups")
                    g = raw.size // n_all
                    if groups is not None and g != groups:
                        raise fc.StepFailed(f"{m}: masks disagree on the group count ({g} vs {groups})")
                    groups = g
                    keep = T.keep_from_remove(raw, n_all, g)[:n]
                    path = folder / f"{kind}_seed{s}.bin"
                    keep.tofile(path)
                    files[kind] = _rel(ctx, path)
                    files[f"{kind}_drawn_share"] = float(keep.mean())
                out[m][s] = files
            out[m]["groups"] = int(groups or 0)
            print(f"  {m}: {groups} groups; table draws {100.0 * np.mean([out[m][s]['table_drawn_share'] for s in info['seeds']]):.1f} % "
                  f"of groups, network {100.0 * np.mean([out[m][s]['net_drawn_share'] for s in info['seeds']]):.1f} %")
        return {"keep": out}
    return Stage("masks", guarded(fn), "132's bucket masks and 100's network masks as keep files (1 = draw the group)")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        MS.bind(fc.REPO / SRC["idea95_root"], ctx.out["recorded"])
        seeds = [str(int(s)) for s in ctx.p["seeds"]]
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info, keep = ctx.out["meshes"][m], ctx.out["keep"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = folder / "view_rows.txt"
            rows_file.write_text("".join(f"{v}\n" for v in info["views"]), encoding="utf-8")
            prefix = folder / "run"
            arms: List[str] = []
            for token in T.LIVE_TOKENS:
                arms += ["--arm", token]
            for s in seeds:
                arms += ["--arm", f"{T.table_arm(s)}=mask:{ctx.root / keep[s]['table']}"]
            for s in seeds:
                arms += ["--arm", f"{T.net_arm(s)}=mask:{ctx.root / keep[s]['net']}"]
            args = [TOOL, "--mode", "draw", *info["mesh_args"], "--max-group", str(int(CFG95["max_group"])),
                    "--poses", str(MS.measured_dir(m) / "poses.csv"), "--view-rows", str(rows_file), "--out", str(prefix),
                    "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--draws", str(int(CFG["draws"])), "--live-draws", str(int(CFG["live_draws"])),
                    "--order-seed", str(int(CFG["order_seed"])), *arms]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            draw_path = Path(f"{prefix}_draw.csv")
            if not draw_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {draw_path.name} (exit {proc.returncode})")
            header, rows = read_draw_csv(draw_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{m}: {problem}; the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{m}: draw.csv header: " + "; ".join(problems))
            skipped = set(_skipped(header))
            views = [v for v in info["views"] if v not in skipped]
            G.check_rows(rows, views, T.arm_names(ctx.p["seeds"]))
            timed[m] = {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "header": dict(header),
                        "skipped": sorted(skipped)}
            print(f"  {m}: timed on {len(views)} views ({len(skipped)} skipped), {len(T.arm_names(ctx.p['seeds']))} arms")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool with the A/A pair, two live cullers, the table and the network per "
                                        "seed; header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [str(int(s)) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = T.arm_names(ctx.p["seeds"])
        problems: List[str] = []
        per_view: Dict[str, Any] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            info, timed = ctx.out["meshes"][m], ctx.out["timed"][m]
            _, rows = read_draw_csv(ctx.root / timed["draw"])
            skipped = set(timed["skipped"])
            keep_idx = [i for i, v in enumerate(info["views"]) if v not in skipped]
            views = [info["views"][i] for i in keep_idx]
            dirs = np.asarray([info["direction_id"][i] for i in keep_idx], np.int64)
            costs: Dict[str, np.ndarray] = {}
            for arm in arms:
                decision = 0.0
                if arm.startswith("table_seed"):
                    decision = info["seeds"][arm[len("table_seed"):]]["lookup_ns"]
                elif arm.startswith("net_seed"):
                    decision = info["seeds"][arm[len("net_seed"):]]["net_inference_ns"]
                costs[arm] = T.frame_cost(G.series(rows, arm, views, "median_ns"), G.series(rows, arm, views, "cpu_ns"),
                                          decision, arm)
            groups = int(ctx.out["keep"][m]["groups"])
            per_view[m] = {"dirs": dirs, "costs": costs}
            per_mesh[m] = {
                "tier": info["tier"], "triangles": info["triangles"], "groups": groups, "views": len(views),
                "mean_frame_ns": {a: float(np.mean(costs[a])) for a in arms},
                "gpu_ns_mean": {a: float(np.mean(G.series(rows, a, views, "median_ns"))) for a in arms},
                "cpu_ns_mean": {a: float(np.mean(G.series(rows, a, views, "cpu_ns"))) for a in arms},
                "queries_mean": {a: float(np.mean([r["queries"] for r in rows if r["arm"] == a])) for a in arms},
                "drawn_group_share": {a: float(np.mean([r["visible_groups"] for r in rows if r["arm"] == a])) / max(groups, 1)
                                      for a in arms},
                "holes_per_view_table": {s: info["seeds"][s]["holes_per_view"] for s in seeds},
                "net_hole_share": {s: info["seeds"][s]["net_hole_share"] for s in seeds},
                "lookup_ns": {s: info["seeds"][s]["lookup_ns"] for s in seeds}}

        tiers: Dict[str, List[str]] = {}
        for m in order:
            tiers.setdefault(per_mesh[m]["tier"], []).append(m)
        level = BAR.CI_LEVEL
        units: Dict[str, Any] = {}
        for unit, meshes in tiers.items():
            # The shared direction set of the tier: directions that keep at least one view on every mesh of the tier.
            ids = np.asarray(sorted(set.intersection(*[set(per_view[m]["dirs"].tolist()) for m in meshes])), np.int64)
            sums: Dict[str, Dict[str, np.ndarray]] = {}
            for m in meshes:
                keep = np.isin(per_view[m]["dirs"], ids)
                sums[m] = {a: P.direction_sums(per_view[m]["costs"][a][keep], per_view[m]["dirs"][keep], ids) for a in arms}
            draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
            base = {m: T.faster_live(sums[m]) for m in meshes}
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = P.pooled_median_ci({m: [sums[m][T.table_arm(s)] for s in seeds] for m in meshes},
                                      {m: sums[m][base[m]] for m in meshes}, draws, level)
            reported = {
                "net_vs_live": P.pooled_median_ci({m: [sums[m][T.net_arm(s)] for s in seeds] for m in meshes},
                                                  {m: sums[m][base[m]] for m in meshes}, draws, level),
                "full_vs_live": P.pooled_median_ci({m: [sums[m]["full"]] for m in meshes},
                                                   {m: sums[m][base[m]] for m in meshes}, draws, level),
                "table_vs_full": P.pooled_median_ci({m: [sums[m][T.table_arm(s)] for s in seeds] for m in meshes},
                                                    {m: sums[m]["full"] for m in meshes}, draws, level),
                "live16_vs_live": P.pooled_median_ci({m: [sums[m]["live16"]] for m in meshes},
                                                     {m: sums[m]["live"] for m in meshes}, draws, level)}
            units[unit] = {"meshes": meshes, "baseline": base, "directions": int(len(ids)), "control": control,
                           "gate": gate, "reported": reported}
            ctx.metrics[f"median_ratio_vs_live_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_live_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: table vs faster live {_f(gate['median'])} ({T.pct_faster(gate['median'])}, CI upper "
                  f"{_f(gate['ci_upper'])}); A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            short = [u for u, ms in tiers.items() if len(ms) < Z.MESHES_PER_TIER]
            if short or len(tiers) < T.UNITS_EXPECTED:
                problems.append(f"tiers short of meshes: {short or sorted(tiers)}")
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed table / faster-live ratio "
                                       "and its joint CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        seeds = [str(int(s)) for s in ctx.p["seeds"]]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_live": u["gate"]["median"], "ci_upper_vs_live": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | table / faster live (pooled, worst seed) | in plain words | CI upper | live baseline per mesh "
                 "| A/A | A/A half-width | gate |", "|---|---:|---:|---|---:|---|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            base = ", ".join(f"{m}: {b}" for m, b in u["baseline"].items())
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | table {T.pct_faster(g['median'])} | "
                         f"{_f(g['ci_upper'])} | {base} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", "## Reported (never gated), pooled per tier", "",
                  "| tier | network (with inference) vs live | whole mesh, back-face only, vs live | table vs whole mesh | "
                  "live per 16 groups vs per group |", "|---|---|---|---|---|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {T.pct_faster(r['net_vs_live']['median'])} | {T.pct_faster(r['full_vs_live']['median'])} "
                         f"| {T.pct_faster(r['table_vs_full']['median'])} | {T.pct_faster(r['live16_vs_live']['median'])} |")
        earned = {u: bool(np.isfinite(x["reported"]["table_vs_full"]["ci_upper"]) and x["reported"]["table_vs_full"]["ci_upper"] < 1.0)
                  for u, x in units.items()}
        ctx.metrics["tiers_table_beats_whole_mesh"] = float(sum(earned.values()))
        lines += ["", "Earned or not (declared before the run, reported, never gated): a tier's pass is a win only when the "
                  "table also beats the whole mesh drawn with back-face culling only (table / whole mesh CI upper < 1); "
                  "where the whole mesh beats the live culler as well, a pass is \"PASS by the rule, not a win\". "
                  + ", ".join(f"{u}: {'earned' if e else 'not earned'} (table vs whole mesh "
                              f"{T.pct_faster(units[u]['reported']['table_vs_full']['median'])}, CI upper "
                              f"{_f(units[u]['reported']['table_vs_full']['ci_upper'])})" for u, e in earned.items()) + "."]
        lines += ["", "## Per mesh: mean frame cost per view in microseconds (max(GPU, CPU) + decision)", "",
                  "| mesh | groups | full | live | live16 | table (seeds) | network (seeds) | groups drawn: live, table | "
                  "table holes per view (seeds) |", "|---|---:|---:|---:|---:|---|---|---|---|"]
        for m, s in per_mesh.items():
            fr = s["mean_frame_ns"]
            tab = ", ".join(f"{fr[T.table_arm(x)] / 1000.0:.1f}" for x in seeds)
            net = ", ".join(f"{fr[T.net_arm(x)] / 1000.0:.1f}" for x in seeds)
            dr = s["drawn_group_share"]
            tdr = float(np.mean([dr[T.table_arm(x)] for x in seeds]))
            holes = ", ".join(f"{s['holes_per_view_table'][x]:.3f}" for x in seeds)
            lines.append(f"| {m} | {s['groups']} | {fr['full'] / 1000.0:.1f} | {fr['live'] / 1000.0:.1f} | "
                         f"{fr['live16'] / 1000.0:.1f} | {tab} | {net} | {100.0 * dr['live']:.0f} %, {100.0 * tdr:.0f} % | {holes} |")
        lines += ["", "## What this does not say", "",
                  "- Frame cost is max(GPU, CPU) per draw of one isolated view, hot caches, one mesh resident; not a game frame.",
                  "- The live cullers query idea 79's groups (or 16 consecutive ones) with box queries; an engine with Hi-Z or "
                  "a GPU-driven culling pass may be faster than both. Idea 101's level-by-level query pass (far slower) is not "
                  "the baseline.",
                  "- The table's answers come from idea 132's training views; the held-out views are unseen directions served "
                  "by the nearest bucket. Holes are reported from idea 132's records, raw.",
                  "- The decision times are recorded ones (idea 132's lookup, idea 100's ONNX inference), added per frame.",
                  "- One laptop and GPU model (RTX 3080 Laptop). Quick runs use one mesh, one seed, a few views; never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:12]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    common=dict(config=CFG, warmup=int(CFG["warmup"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"]]}),
    # Full: idea 96's 9 merged meshes, 3 seeds, every held-out far cap view, 20 timed rounds.
    full=dict(mesh_names=Z.group_names(), expected_units=T.UNITS_EXPECTED, seeds=list(CFG["seeds"]),
              repeats=int(CFG["repeats"]), views=0),
    # Quick: one mesh, one seed, a few views, 3 timed rounds. Wiring only, never a verdict.
    quick=dict(mesh_names=[CFG["quick_mesh"]], expected_units=1, seeds=list(CFG["quick_seeds"]),
               repeats=int(CFG["quick_repeats"]), views=int(CFG["quick_views"])),
)

STAGES = [source_stage(), tool_stage(), masks_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
