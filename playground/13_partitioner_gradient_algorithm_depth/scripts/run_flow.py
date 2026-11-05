"""
Idea 13 - partitioner gradient Phase 2 (algorithm + split depth), declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_partitioner_gradient_algorithm_depth.md

Gate D first: is per-view depth worth learning? It is measured here and is this idea's pre-check (rule 4).

    collect_pairs        nosp_partitioner_gradient --pairs: every (entrant, rung) on Phase 1's pose set
    gate_d_depth_audit   nosp_partitioner_gradient --depth-audit, rows (a) to (e), recomputed in gate_d.py and
                         compared with the tool; default rungs compared with idea 10's slots bit for bit.
                         "Fixed rungs suffice" on both workloads ends FAIL here. A boundary-rule hit that could
                         change that ends INCOMPLETE, because the tool has no ladder override
    the rest             declared with S.not_implemented, so the flow shows its full shape: not built while
                         Gate D blocks them (README, "What is not built")

Arm-versus-SAH costs are reported in the summary and the verdict detail; they are not part of any gate.
The gate is PROVISIONAL: the owner has not confirmed it.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
for _path in (IDEA.parent / "_shared", Path(__file__).resolve().parent):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import flow_common as fc  # type: ignore # noqa: E402

if str(fc.REPO / "tools" / "training") not in sys.path:
    sys.path.insert(0, str(fc.REPO / "tools" / "training"))

import gate_d as D  # noqa: E402
import nosp_gradient_schema as G  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

VARIANT = "whole-view"
WORKLOAD = "both"
EXE = fc.BIN / S.GRADIENT_BIN
SAH_LABEL = "flatbvh-sah"            # plain SAH: FlatBvhSah at its default rung, leaf 8 and maxDepth 12
BRUTE_LABEL = "bruteforce"
PHASE1_IDEA = IDEA.parent / "10_partitioner_gradient_whole_view"
PHASE1_SLOTS = {"bruteforce": BRUTE_LABEL, "flatbvh-sah-leaf8": SAH_LABEL, "pca-oriented": "pca-oriented"}  # Phase 1 label -> pair entrant
GAIN_MIN_PCT = 0.5                   # plan section 5
JITTER_MAX = 1.0                     # plan section 5: switches per cell on the jitter path
INFERENCE_MAX_MS = 0.1               # plan section 5
SEEDS = (1337, 2024, 7)              # plan Stage 2 Item 5
SPLITS = ("interleaved", "cap_holdout", "distance_holdout")  # plan Stage 2 Item 5

GATE = ("for every seed x split: Model 5's pooled realized cost on the held-out poses, on the pruned pair subset "
        f"at the knee with its memory stated, is at least {GAIN_MIN_PCT} % below both Phase 1 Model 4 and Model 4 at "
        f"the best fixed rungs, with <= {JITTER_MAX:g} switch per cell on the jitter path and inference < "
        f"{INFERENCE_MAX_MS} ms on CPU. Pre-check (Gate D): depth is worth learning only if 1 - C(a)/C(b) >= "
        f"{D.WORTH_LEARNING_PCT:g} % on >= {D.MIN_LEVELS} depth levels of a workload; if neither workload clears it, "
        "fixed per-algorithm best rungs suffice and the flow ends FAIL before training")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("gain_vs_model4_pct", ">=", GAIN_MIN_PCT),
              Criterion("gain_vs_model4_best_fixed_rungs_pct", ">=", GAIN_MIN_PCT),
              Criterion("jitter_switches_per_cell", "<=", JITTER_MAX),
              Criterion("inference_ms", "<", INFERENCE_MAX_MS)),
    quantifier_phrase="for every seed x split:",
    min_units=len(SEEDS) * len(SPLITS), model_scored=True, min_seeds_full=len(SEEDS),
    baseline="Phase 1 Model 4 and Model 4 at Gate D's best fixed rungs, on the same held-out poses",
    notes="Numbers from plan section 5; awaiting owner confirmation. 'Every seed x split' is the implementer's reading "
          "of the plan's '3 seeds' plus its three splits")

PROVISIONAL = "PROVISIONAL: the owner has not confirmed the gate"
COLLECT_FLAGS = ("--pairs", "--depth-audit", "--variant", "--workload", "--out", "--threads", "--radius-scales",
                 "--directions", "--rays", "--look-offsets", "--look-azimuths", "--seed")
COLLECT_FILES = ("records.bin", "ladders.json", "manifest.json", "union_vs_full.csv")
CONTEXT_IDEAS = (("10_partitioner_gradient_whole_view", ("netGainPct_pooled_W_ray", "netGainPct_pooled_W_cull")),
                 ("11_partitioner_gradient_mesh_chunks", ("netGainPct_pooled_k2_W_cull",)),
                 ("12_partitioner_gradient_frustum_cells", ("bestPooledNetGainPct_W_ray", "bestPooledNetGainPct_W_cull")),
                 ("25_partitioner_gradient_frustum_cells_exact_depth", ("bestPooledNetGainPct_W_ray", "bestPooledNetGainPct_W_cull")),
                 ("39_recursive_node_wise_adaptive_depth", ("precheck_oracle_gain_pct",)),
                 ("52_frustum_cell_node_wise", ("precheck_best_net_gain_pct", "precheck_best_oracle_vs_sah_pct")))


# -- helpers --------------------------------------------------------------------------------

def slot_table(ds: Any) -> D.Slots:
    return D.Slots(entrant=ds.slot_entrant_ids, rung=ds.slot_rungs, requested=ds.slot_requested,
                   default=ds.slot_is_default_rung)


def find_slot(ds: Any, slots: D.Slots, label: str) -> int:
    """The default-rung slot of the entrant whose labels start with `label`."""
    found = [s for s, name in enumerate(ds.slot_labels) if name.startswith(label) and slots.default[s]]
    if len(found) != 1:
        raise fc.StepFailed(f"expected one default-rung '{label}' slot, found {found} in {ds.slot_labels}")
    return found[0]


def read_full_visible(directory: Path, ds: Any) -> np.ndarray:
    """fullVisible per pose from union_vs_full.csv, in the records' pose order."""
    with (directory / "union_vs_full.csv").open(newline="", encoding="utf-8") as handle:
        table = {int(row["poseId"]): int(row["fullVisible"]) for row in csv.DictReader(handle)}
    ids = [int(p) for p in ds.poses["poseId"]]
    missing = [p for p in ids if p not in table]
    if missing or len(table) != len(ids):
        raise fc.StepFailed(f"union_vs_full.csv has {len(table)} poses, the records {len(ids)}; missing {missing[:5]}")
    return np.array([table[p] for p in ids], dtype=np.int64)


def phase1_comparison(ctx: Context, ds: Any, slots: D.Slots, costs: Dict[str, np.ndarray]) -> Dict[str, Any]:
    """Plan rule 2 against idea 10's records of the same mode. A real mismatch stops the flow: the pair and
    Phase 1 numbers would no longer be comparable. A record that is absent or differs is reported, not failed."""
    directory = fc.output_root(PHASE1_IDEA, ctx.mode) / "01_collect" / f"{VARIANT}_{WORKLOAD}"
    if not (directory / "records.bin").is_file():
        return {"status": "missing", "note": f"no records at {directory}"}
    try:
        phase1 = G.read_gradient_records(directory)
    except G.GradientFormatError as exc:
        return {"status": "missing", "note": str(exc)}
    mapping = {ds.slot_labels[find_slot(ds, slots, entrant)]: phase1_label for phase1_label, entrant in PHASE1_SLOTS.items()}
    result = D.phase1_parity(ds, phase1, mapping)
    result["records_sha256"] = phase1.sha256
    if result["status"] == "mismatch":
        raise fc.StepFailed(f"default rungs do not reproduce idea 10's slots on the same poses: {result['slots']}")
    if result["status"] == "match":
        # Idea 10's bucket also holds leaf sizes 4 and 16, a knob this idea does not sweep (plan section 1.4).
        result["bucket_oracle_cost"] = {w: float(phase1.costs(w).min(axis=2).sum()) for w in G.WORKLOADS}
        result["pair_oracle_vs_bucket_oracle_pct"] = {
            w: 100.0 * (1.0 - float(costs[w].min(axis=1).sum()) / result["bucket_oracle_cost"][w]) for w in G.WORKLOADS}
    return result


def context_records() -> List[Dict[str, Any]]:
    """The neighbouring ideas' recorded full verdicts, for the report. Never an input to this idea's outcome."""
    rows = []
    for name, keys in CONTEXT_IDEAS:
        path = fc.output_root(IDEA.parent / name, "full") / "verdict.json"
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            rows.append({"idea": name, "verdict": "no record"})
            continue
        metrics = doc.get("key_metrics", {})
        rows.append({"idea": name, "verdict": doc.get("verdict"), "finished_utc": doc.get("finished_utc"),
                     "metrics": {k: metrics.get(k) for k in keys}})
    return rows


def _context_gain(rows: List[Dict[str, Any]], idea_prefix: str, key: str) -> Optional[float]:
    for row in rows:
        if row["idea"].startswith(idea_prefix):
            value = row.get("metrics", {}).get(key)
            return float(value) if value is not None else None
    return None


def _pooled(result: Dict[str, Any]) -> Dict[str, Any]:
    return next(r for r in result["rows"] if r["level"] == D.POOLED)


def _rungs_text(ds: Any, slots: D.Slots, result: Dict[str, Any]) -> str:
    return ", ".join(ds.slot_labels[s] for e, s in result["best_fixed_slot"].items() if len(slots.of(e)) > 1)


def workload_section(workload: str, ds: Any, slots: D.Slots, result: Dict[str, Any],
                     edges: List[Dict[str, Any]], bounds: Optional[Dict[int, float]]) -> List[str]:
    lines = [f"## {workload}", "",
             f"Rule: **{'depth worth learning' if result['depth_worth_learning'] else 'fixed rungs suffice'}** "
             f"({result['levels_reaching']} level(s) reach {D.WORTH_LEARNING_PCT:g} %, {D.MIN_LEVELS} needed; pooled never counts). "
             f"Best fixed rungs: {_rungs_text(ds, slots, result)}. Best fixed pair: {ds.slot_labels[result['best_pair_slot']]}.", "",
             "| level | radius x | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair | "
             "SAH | 1-a/b % | 1-a/c % | (a) vs SAH % | (b) vs SAH % | (c) vs SAH % | (d) vs SAH % |",
             "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in result["rows"]:
        name = "pooled" if r["level"] == D.POOLED else str(r["level"])
        radius = "" if r["level"] == D.POOLED else f"{float(ds.radius_scales[r['level']]):g}"
        lines.append(f"| {name} | {radius} | {r['cells']} | {r['cost_a']:.1f} | {r['cost_b']:.1f} | {r['cost_c']:.1f} | "
                     f"{r['cost_d']:.1f} | {r['cost_sah']:.1f} | {r['gain_depth_pct']:.3f} | {r['gain_phase1_pct']:.3f} | "
                     f"{r['a_vs_sah_pct']:.3f} | {r['b_vs_sah_pct']:.3f} | {r['c_vs_sah_pct']:.3f} | {r['d_vs_sah_pct']:.3f} |")
    if _pooled(result)["cost_b"] > _pooled(result)["cost_c"]:
        lines += ["", "Note: pooled (b) costs more than (c). Each entrant's fixed rung minimises that entrant alone, not the "
                      "per-cell argmin across entrants, so handing (b)'s rungs to Phase 1 would not improve its oracle here."]
    lines += ["", "(e) depth spread, pooled: "
              + ", ".join(f"entrant {e} {100.0 * v:.2f} %" for e, v in _pooled(result)["spread"].items()), "",
              "Boundary rule (end rung wins on > 5 % of cells):", "",
              "| entrant | first rung | share | last built rung | share at ladder top | top saturated | low fires | high fires |",
              "|---:|---:|---:|---:|---:|---|---|---|"]
    lines += [f"| {b['entrant']} | {b['first_requested']} | {100.0 * b['share_low']:.2f} % | {b['last_requested']} | "
              f"{100.0 * b['share_top']:.2f} % | {b['top_saturated']} | {b['low_triggered']} | {b['high_triggered']} |"
              for b in edges]
    if bounds is not None:
        lines += ["", "Most `1 - C(a)/C(b)` could reach per level with any added rung (cn + co x visible against BruteForce): "
                  + ", ".join(f"level {k} {v:.3f} %" for k, v in bounds.items())]
    return lines + [""]


def summary_lines(ctx: Context, ds: Any, slots: D.Slots, audits: Dict[str, Dict[str, Any]],
                  edges: Dict[str, List[Dict[str, Any]]], bounds: Dict[str, Optional[Dict[int, float]]],
                  parity: Dict[str, Any], status: Dict[str, Any], context: List[Dict[str, Any]],
                  excluded: List[str]) -> List[str]:
    sah = find_slot(ds, slots, SAH_LABEL)
    lines = [f"# Idea 13: Gate D depth audit ({ctx.mode})", "",
             f"Gate: {GATE}  ", f"{PROVISIONAL}.", "",
             f"Collection: variant {VARIANT}, {ds.pose_count} poses, {ds.level_count} levels, {ds.rays}^2 rays, "
             f"{ds.slot_count} pair slots ({', '.join(ds.slot_labels)}), {sum(ds.slot_memory_bytes)} bytes cached; "
             f"SAH = {ds.slot_labels[sah]}, {ds.slot_memory_bytes[sah]} bytes.", "",
             f"**Pre-check outcome: {status['status']}** "
             + (f"(clears on {status['workloads']})" if status["workloads"] else "")
             + (f"(unresolved on {status['unresolved']})" if status["unresolved"] else ""), ""]
    for workload in G.WORKLOADS:
        lines += workload_section(workload, ds, slots, audits[workload], edges[workload], bounds[workload])
    lines += ["## Default rungs against idea 10", "", f"Status: {parity['status']}. {parity.get('note', '')}"]
    lines += [f"- {k}: {'identical' if v else 'DIFFERENT'}" for k, v in parity.get("slots", {}).items()]
    for workload, value in parity.get("pair_oracle_vs_bucket_oracle_pct", {}).items():
        lines.append(f"- {workload}: pair oracle against idea 10's whole bucket oracle (it also holds leaf sizes 4 and 16): {value:.3f} %")
    lines += ["", "## Entrants not measured", "", *(f"- {e}" for e in excluded), "",
              "## Context, not this idea's measurement", "",
              "| idea | verdict | finished | recorded metrics |", "|---|---|---|---|"]
    lines += [f"| {r['idea']} | {r['verdict']} | {r.get('finished_utc', '')} | {r.get('metrics', '')} |" for r in context]
    return lines + [""]


def record_metrics(ctx: Context, ds: Any, audits: Dict[str, Dict[str, Any]],
                   edges: Dict[str, List[Dict[str, Any]]], bounds: Dict[str, Optional[Dict[int, float]]],
                   parity: Dict[str, Any]) -> None:
    ctx.metrics["pair_slots"] = float(ds.slot_count)
    ctx.metrics["pair_bucket_memory_bytes"] = float(sum(ds.slot_memory_bytes))
    for workload, result in audits.items():
        pooled = _pooled(result)
        ctx.metrics[f"gate_d_levels_reaching_{workload}"] = float(result["levels_reaching"])
        ctx.metrics[f"gate_d_best_level_gain_pct_{workload}"] = round(max(r["gain_depth_pct"] for r in result["rows"] if r["level"] != D.POOLED), 4)
        ctx.metrics[f"gate_d_pooled_gain_pct_{workload}"] = round(pooled["gain_depth_pct"], 4)
        ctx.metrics[f"phase1_to_phase2_pooled_gain_pct_{workload}"] = round(pooled["gain_phase1_pct"], 4)
        for arm, name in (("a", "pair_oracle"), ("b", "best_fixed_rungs"), ("c", "default_rungs"), ("d", "best_fixed_pair")):
            ctx.metrics[f"{name}_vs_sah_pct_{workload}"] = round(pooled[f"{arm}_vs_sah_pct"], 4)
        ctx.metrics[f"best_fixed_rungs_vs_default_rungs_pct_{workload}"] = round(100.0 * (1.0 - pooled["cost_b"] / pooled["cost_c"]), 4)
        ctx.metrics[f"boundary_rule_hits_{workload}"] = float(sum(b["low_triggered"] + b["high_triggered"] for b in edges[workload]))
        if bounds[workload] is not None:
            ctx.metrics[f"gate_d_levels_able_to_reach_{workload}"] = float(
                sum(1 for v in bounds[workload].values() if v >= D.WORTH_LEARNING_PCT - D.BOUNDARY_EPS))
    for workload, value in parity.get("pair_oracle_vs_bucket_oracle_pct", {}).items():
        ctx.metrics[f"pair_oracle_vs_idea10_bucket_oracle_pct_{workload}"] = round(value, 4)


def outcome_text(audits: Dict[str, Dict[str, Any]], bounds: Dict[str, Optional[Dict[int, float]]],
                 edges: Dict[str, List[Dict[str, Any]]], ds: Any, slots: D.Slots, context: List[Dict[str, Any]]) -> str:
    parts = []
    for workload, result in audits.items():
        pooled = _pooled(result)
        best = max(r["gain_depth_pct"] for r in result["rows"] if r["level"] != D.POOLED)
        text = (f"{workload}: {result['levels_reaching']}/{len(result['rows']) - 1} levels reach {D.WORTH_LEARNING_PCT:g} % "
                f"(best level {best:.3f} %, pooled {pooled['gain_depth_pct']:.3f} %), against SAH pooled: pair oracle "
                f"{pooled['a_vs_sah_pct']:.3f} %, best fixed rungs {pooled['b_vs_sah_pct']:.3f} %, default rungs "
                f"{pooled['c_vs_sah_pct']:.3f} %, best fixed pair {pooled['d_vs_sah_pct']:.3f} %; best fixed rungs {_rungs_text(ds, slots, result)}")
        fired = [b["entrant"] for b in edges[workload] if b["low_triggered"] or b["high_triggered"]]
        if fired and bounds[workload] is not None:
            able = sum(1 for v in bounds[workload].values() if v >= D.WORTH_LEARNING_PCT - D.BOUNDARY_EPS)
            text += (f"; boundary rule fires on entrants {fired} and the ladders were not extended, but at most {able} "
                     "level(s) could reach the threshold with any added rung")
        parts.append(text)
    gain39 = _context_gain(context, "39_", "precheck_oracle_gain_pct")
    gain52 = _context_gain(context, "52_", "precheck_best_net_gain_pct")
    parts.append(f"context, not this measurement: idea 39 oracle stop gain {'no record' if gain39 is None else f'{gain39:.3f} %'}, "
                 f"idea 52 oracle per-cell depth net gain {'no record' if gain52 is None else f'{gain52:.3f} %'}; {PROVISIONAL}")
    return "; ".join(parts)


# -- stages ---------------------------------------------------------------------------------

def collect_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        S.gradient_preflight(ctx, "collect_pairs", flags=COLLECT_FLAGS, exe=EXE)
        out = ctx.stage_dir / f"{VARIANT}_{WORKLOAD}"
        p = ctx.p
        # --threads 0: every core. The tool's output is byte-identical for any thread count
        # (CTest gradient_pairs_pytest), so this is not a parameter of the result.
        fc.run([EXE, "--pairs", "--variant", p["variant"], "--workload", p["workload"], "--out", out, "--threads", 0,
                "--radius-scales", p["radius_scales"], "--directions", p["directions"], "--rays", p["rays"],
                "--look-offsets", p["look_offsets"], "--look-azimuths", p["look_azimuths"], "--seed", p["seed"]],
               log=ctx.stage_dir / "collect_pairs.log")
        missing = [name for name in COLLECT_FILES if not (out / name).is_file()]
        if missing:
            raise fc.StepFailed(f"collect_pairs: {out} is missing {missing}")
        return {"dataset": str(out)}
    return Stage("collect_pairs", fn, "nosp_partitioner_gradient --pairs: every (entrant, rung) on Phase 1's pose set")


def gate_d_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        directory = Path(ctx.out["dataset"])
        fc.run([EXE, "--depth-audit", directory, "--out", ctx.stage_dir], log=ctx.stage_dir / "depth_audit.log")
        try:
            ds = G.read_gradient_records(directory)
        except G.GradientFormatError as exc:
            raise fc.StepFailed(f"gate_d_depth_audit: {exc}") from exc
        if not ds.is_pairs or ds.cell_count != 1:
            raise fc.StepFailed(f"gate_d_depth_audit: expected a whole-view pair collection, got version {ds.version}, {ds.cell_count} cells")

        slots = slot_table(ds)
        sah, brute = find_slot(ds, slots, SAH_LABEL), find_slot(ds, slots, BRUTE_LABEL)
        levels = ds.poses["depthLevel"]
        full_visible = read_full_visible(directory, ds)
        costs, audits, edges, bounds, problems = {}, {}, {}, {}, []
        for workload in G.WORKLOADS:
            costs[workload] = ds.costs(workload)[:, 0, :]
            audits[workload] = D.audit(costs[workload], levels, slots, sah)
            cpp = json.loads((ctx.stage_dir / f"depth_audit_{workload}.json").read_text(encoding="utf-8"))
            problems += [f"{workload}: {p}" for p in D.cross_check(cpp, audits[workload], slots)]
            edges[workload] = D.boundary(ds.best_rungs(workload)[:, 0, :], ds.entrant_ids, ds.entrant_rung_count, slots)
            argmins = np.stack([np.array(slots.rung)[slots.of(e)][np.argmin(costs[workload][:, slots.of(e)], axis=1)]
                                for e in ds.entrant_ids], axis=1)
            if not np.array_equal(argmins, ds.best_rungs(workload)[:, 0, :]):
                problems.append(f"{workload}: stored bestRungPerEntrant differs from the argmin over the raw counters")
        if problems:
            raise fc.StepFailed("gate_d_depth_audit: the C++ audit and the recomputation disagree: " + "; ".join(problems[:10]))
        try:
            bounds["W_cull"] = D.cull_gain_upper_bounds(costs["W_cull"], levels, full_visible, brute, ds.weights["cn"], ds.weights["co"])
        except ValueError as exc:
            raise fc.StepFailed(f"gate_d_depth_audit: {exc}") from exc
        bounds["W_ray"] = None  # no comparable floor exists for rays: a boundary hit there stays unresolved

        status = D.precheck_status({w: {"worth": audits[w]["depth_worth_learning"],
                                        "triggered": [b for b in edges[w] if b["low_triggered"] or b["high_triggered"]],
                                        "upper_bounds": bounds[w]} for w in G.WORKLOADS})
        parity = phase1_comparison(ctx, ds, slots, costs)
        context = context_records()
        excluded = json.loads((directory / "ladders.json").read_text(encoding="utf-8"))["excluded"]
        record_metrics(ctx, ds, audits, edges, bounds, parity)

        report = ctx.stage_dir / "gate_d_summary.md"
        report.write_text("\n".join(summary_lines(ctx, ds, slots, audits, edges, bounds, parity, status, context, excluded)),
                          encoding="utf-8")
        (ctx.stage_dir / "gate_d.json").write_text(json.dumps(
            {"status": status, "audits": audits, "boundary": edges, "bounds": bounds, "phase1_parity": parity,
             "records_sha256": ds.sha256, "context": context}, indent=2, default=str), encoding="utf-8")
        print(report.read_text(encoding="utf-8"), flush=True)

        where = report.relative_to(ctx.root).as_posix()
        detail = outcome_text(audits, bounds, edges, ds, slots, context)
        if status["status"] == "undetermined":
            raise Incomplete(f"Gate D undetermined: the boundary rule fires on {status['unresolved']}, the tool has no ladder "
                             f"override to extend it (plan section 1.2), and no bound rules out a change; {detail}; report {where}")
        if status["status"] == "suffices":
            raise GateFailed(f"fixed per-algorithm best rungs suffice: Gate D clears on neither workload. {detail}; report {where}")
        return {"gate_d_summary": str(report), "gate_d_workloads": status["workloads"], "gate_d_detail": detail}
    return Stage("gate_d_depth_audit", fn, f"1 - C(a)/C(b) >= {D.WORTH_LEARNING_PCT:g} % on >= {D.MIN_LEVELS} levels of a workload, else FAIL (rule 4)")


# Not built: nothing past Gate D has a reason to run unless it clears. Where a tool exists the entry names it.
UNBUILT: Tuple[Tuple[str, str], ...] = (
    ("prune_pairs", "plan Stage 2 Item 4: PairPruner exists in nosp_core, with no command line to reach it; fit on the training split only"),
    ("train_model4_baselines", "plan Stage 2 Item 7: Phase 1 Model 4 and Model 4 at Gate D's best fixed rungs, the gate's two baselines; neither has been trained"),
    ("train_model5", "plan Stage 2 Item 5: tools/training/train_algo_depth.py exists, untrained; 3 seeds x 3 splits, on the workload(s) Gate D clears"),
    ("export_model5", "plan Stage 1 Item 4: tools/training/export_algo_depth_onnx.py exists, never run on real data"),
    ("runtime_pair_switch", "plan Stage 2 Item 6: StructureSwitchController pair mode, hysteresis on a pair, uncachedDecodes; AlgoDepthDecoder exists, the controller mode does not"),
    ("phase2_eval", "plan Stage 2 Item 7: realized cost per seed x split, jitter path, inference time; needs runtime_inference_replay over pairs"),
    ("summary", "the one deciding stage: GATE_SPEC.evaluate over seed x split, then ctx.decide_gate"),
)


def declared_stages() -> List[Stage]:
    return [collect_stage(), gate_d_stage(), *[S.not_implemented(name, what) for name, what in UNBUILT]]


# The Phase 1 pose set (plan Stage 2 Item 2): idea 10's params, so default rungs can be compared with it bit for bit.
PARAMS = Params(
    common=dict(variant=VARIANT, workload=WORKLOAD, look_offsets="0", look_azimuths=4, seed=1337),
    full=dict(radius_scales="0.4,0.6,1,2,4,8", directions=1024, rays=64),
    quick=dict(radius_scales="0.4,8", directions=16, rays=16),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=declared_stages(), gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
