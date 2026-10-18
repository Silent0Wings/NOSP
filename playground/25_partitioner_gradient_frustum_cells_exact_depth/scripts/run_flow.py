"""
Idea 25 — idea 12 (partitioner gradient, variant C, Gate 1) with ONE change: the
view-depth slices span the mesh's EXACT vertex-depth extent along the view axis
(`--slice-range exact`) instead of its bounding sphere's entry/exit (owner decision
2026-10-18, oracle-integrity `tight-obb-depth-intervals`). Measured before this run
(findings 6.48): on the bunny the mesh fills a median 72 % of the sphere range, so
idea 12's slices spend about 28 % of their depth on empty space. Same configurations,
poses, bucket, baseline and Gate 1 as idea 12 (declared below, unchanged); idea 12
and its verdict are untouched.

Idea 12's description, unchanged:

Idea 12 — partitioner gradient, variant C ("cell = screen tile x view-depth slice"), Gate 1.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

The flow, in order:

  01_layout_tests   nosp_frustum_cell_layout_tests: indexing, slice boundaries, sub-frustum
                    tiling, ray parity, per-cell cull parity, union vs full frustum,
                    exhaustive separability, overhead bookkeeping, zero allocation
  02_collect        nosp_partitioner_gradient, once as the whole-view BASELINE and once per
                    configuration (T in {2,4}) x (S in {2,3,4}) x (uniform, log) = 12, all over
                    the same poses and the same bucket
  03_tournament     nosp_partitioner_gradient --tournament <12 dirs> --baseline <whole-view>
  04_gate1_decision the ONE deciding stage: completeness of the 12 x 2 rows, the conservative-
                    test flag, the per-configuration table, the T x T x S cell maps, the verdict

Why a baseline. The plan defines the status quo as ONE structure for the whole bunny with
no layout overhead (parent plan §1.3). Summing one slot over C's own cells would carry C's
own restart and duplicate work into that baseline and hide exactly the price the plan
says must be charged. So the baseline is a whole-view collection over identical poses;
the tool refuses to compare when poses, bucket or mesh differ.

Gate 1 (declared in README.md before any full result, PLAYGROUND_RULES rule 4):

  Rows exist for all 12 configurations x both workloads (pooled and every depth level).
  PASS when, in addition, at least one (configuration, workload) row has a net oracle gain
  1 - C_oracle(overhead charged) / C_globalBest(whole view) >= 1 % on at least one depth
  level; W_cull rows of a configuration whose cell union MISSES objects of the full-frustum
  query are flagged `conservative-test mismatch` and are not ranked. Otherwise FAIL (exit 4,
  every configuration NOTHING TO LEARN). Missing rows: INCOMPLETE (exit 3).
"""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

NET_GAIN_MIN_PCT = 1.0
WORKLOADS = ("W_ray", "W_cull")
EXE = fc.BIN / S.GRADIENT_BIN
TEST_EXE = fc.REPO / "build" / "tests" / "nosp_frustum_cell_layout_tests.exe"
CONFIG_FLAGS = ("--tiles", "--slices", "--spacing", "--threads", "--baseline", "--slice-range")

GATE = ("Gate 1, variant C: tournament rows exist for all 12 (T in {2,4}) x (S in {2,3,4}) x "
        "(uniform, log) configurations x both workloads, with the global best taken from a "
        "whole-view baseline over the same poses and bucket; PASS when at least one "
        "(configuration, workload) has net oracle gain (restart + duplicate overhead charged) "
        f">= {NET_GAIN_MIN_PCT:g}% on at least one depth level (W_cull rows whose cell union "
        "misses full-frustum objects are flagged 'conservative-test mismatch' and not ranked); "
        "otherwise FAIL (exit 4)")


def configs(p: Dict[str, Any]) -> List[Tuple[int, int, str]]:
    tiles = [int(t) for t in str(p["tiles"]).split(",")]
    slices = [int(s) for s in str(p["slices"]).split(",")]
    spacings = str(p["spacings"]).split(",")
    return [(t, s, sp) for t in tiles for s in slices for sp in spacings]


def config_name(t: int, s: int, spacing: str) -> str:
    return f"C_T{t}_S{s}_{spacing}"


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise fc.StepFailed(f"cannot read {path}: {exc}") from exc


# -- 01 layout tests ------------------------------------------------------------

def layout_tests_stage(name: str = "layout_tests") -> Stage:
    def fn(ctx: Context):
        if not TEST_EXE.is_file():
            raise fc.StepFailed(f"{name}: {TEST_EXE} is missing; build the target "
                                f"nosp_frustum_cell_layout_tests in the canonical build/")
        proc = fc.run([TEST_EXE], cwd=fc.REPO, log=ctx.stage_dir / "layout_tests.log")
        summary = [line for line in proc.stdout.splitlines()
                   if not line.startswith("  union_vs_full")]
        (ctx.stage_dir / "layout_tests.md").write_text(
            "# Variant C layout suite\n\n```\n" + "\n".join(summary) + "\n```\n", encoding="utf-8")
        last = summary[-1] if summary else ""
        return {"layout_tests_summary": last}
    return Stage(name, fn, "nosp_frustum_cell_layout_tests (the plan's Stage 3 table)")


# -- 02 collect -----------------------------------------------------------------

def _collect_one(ctx: Context, out: Path, extra: List[str], threads: int) -> None:
    p = ctx.p
    cmd: List[Any] = [EXE, "--workload", "both", "--out", out, "--threads", str(threads), *extra]
    for flag, key in (("--radius-scales", "radius_scales"), ("--directions", "directions"),
                      ("--rays", "rays"), ("--look-offsets", "look_offsets"),
                      ("--look-azimuths", "look_azimuths"), ("--seed", "seed")):
        cmd += [flag, str(p[key])]
    fc.run(cmd, log=out.parent / f"{out.name}.log")
    missing = [f for f in ("records.bin", "manifest.json", "bucket_table.json", "cells.csv",
                           "union_vs_full.csv") if not (out / f).is_file()]
    if missing:
        raise fc.StepFailed(f"collect: {out} is missing {missing}")


def collect_stage(name: str = "collect") -> Stage:
    def fn(ctx: Context):
        S.gradient_preflight(ctx, name, flags=S.GRADIENT_COLLECT_FLAGS[:-1] + CONFIG_FLAGS, exe=EXE)
        threads = int(ctx.p.get("threads") or 0) or max(1, (os.cpu_count() or 2) - 2)
        dirs: Dict[str, str] = {}
        baseline = ctx.stage_dir / "baseline_whole-view"
        _collect_one(ctx, baseline, ["--variant", "whole-view"], threads)
        for t, s, sp in configs(ctx.p):
            out = ctx.stage_dir / config_name(t, s, sp)
            # idea 25's one change: exact vertex-depth slice range (the whole-view
            # baseline does not slice, so it is collected exactly as in idea 12).
            _collect_one(ctx, out, ["--variant", "frustum-cells", "--tiles", str(t),
                                    "--slices", str(s), "--spacing", sp,
                                    "--slice-range", "exact"], threads)
            dirs[config_name(t, s, sp)] = str(out)
        return {"dataset": str(ctx.stage_dir), "baseline_dir": str(baseline), "config_dirs": dirs}
    return Stage(name, fn, "whole-view baseline + 12 frustum-cell collections (same poses, same bucket)")


# -- 03 tournament ----------------------------------------------------------------

def tournament_stage(name: str = "tournament") -> Stage:
    def fn(ctx: Context):
        dirs = list(ctx.out["config_dirs"].values())
        cmd = [EXE, "--tournament", *dirs, "--baseline", ctx.out["baseline_dir"],
               "--out", ctx.stage_dir]
        fc.run(cmd, log=ctx.stage_dir / "tournament.log")
        if not (ctx.stage_dir / "tournament.json").is_file():
            raise fc.StepFailed(f"{name}: no tournament.json in {ctx.stage_dir}")
        return {"tournament_json": str(ctx.stage_dir / "tournament.json"),
                "tournament_md": str(ctx.stage_dir / "tournament.md")}
    return Stage(name, fn, "nosp_partitioner_gradient --tournament <12 dirs> --baseline <whole-view>")


# -- 04 decision ------------------------------------------------------------------

def cell_maps(directory: Path, tiles: int, slices: int, labels: List[str]) -> List[str]:
    """Majority winner per cell per depth level, drawn as T x T screen grids, one per
    slice (the plan's T x T x S small multiple, as text). Cell id = (ty*T + tx)*S + s."""
    winners: Dict[Tuple[str, int, int], Counter] = defaultdict(Counter)
    with (directory / "cells.csv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            winners[(row["workload"], int(row["depthLevel"]), int(row["cell"]))][
                int(row["winnerSlot"])] += 1
    lines: List[str] = []
    levels = sorted({k[1] for k in winners})
    short = [lab.replace("flatbvh-sah-", "sah-") for lab in labels]
    for workload in WORKLOADS:
        for level in levels:
            lines.append(f"{workload}, depth level {level} (majority winner per cell; "
                         f"rows = screen rows top to bottom)")
            for ty in range(tiles):
                parts = []
                for s in range(slices):
                    row = []
                    for tx in range(tiles):
                        counter = winners.get((workload, level, (ty * tiles + tx) * slices + s))
                        slot = counter.most_common(1)[0][0] if counter else None
                        row.append(f"|{short[slot] if slot is not None else '-':>12}|")
                    parts.append("".join(row))
                lines.append("  " + "   ".join(parts))
            lines.append("  " + "   ".join(f"{'slice ' + str(s):^{14 * tiles}}" for s in range(slices)))
            lines.append("")
    return lines


def decision_stage(name: str = "gate1_decision") -> Stage:
    def fn(ctx: Context):
        doc = _json(Path(ctx.out["tournament_json"]))
        rows = doc.get("rows", [])
        outcomes = doc.get("outcomes", [])
        labels_by_variant = doc.get("variantSlotLabels", {})
        cfgs = configs(ctx.p)
        levels_expected = len(str(ctx.p["radius_scales"]).split(","))

        table: List[Dict[str, Any]] = []
        missing_rows: List[str] = []
        for t, s, sp in cfgs:
            cname = config_name(t, s, sp)
            manifest = _json(Path(ctx.out["config_dirs"][cname]) / "manifest.json")
            diag = manifest.get("diagnostics", {})
            flagged = int(diag.get("unionMissingTotal", 0)) > 0
            for workload in WORKLOADS:
                mine = [r for r in rows if r.get("variant") == cname and r.get("workload") == workload]
                pooled = [r for r in mine if r.get("depthLevel") == -1]
                per_level = sorted((r for r in mine if r.get("depthLevel", -1) >= 0),
                                   key=lambda r: r["depthLevel"])
                if not pooled or len(per_level) != levels_expected:
                    missing_rows.append(f"{cname}/{workload}: pooled={len(pooled)} "
                                        f"levels={len(per_level)}/{levels_expected}")
                    continue
                best = max(per_level, key=lambda r: r["netGainPct"])
                table.append({
                    "config": cname, "tiles": t, "slices": s, "spacing": sp, "workload": workload,
                    "pooledNetGainPct": pooled[0]["netGainPct"],
                    "pooledGrossGainPct": pooled[0]["grossGainPct"],
                    "bestLevel": best["depthLevel"], "bestLevelNetGainPct": best["netGainPct"],
                    "levelNetGainPct": [r["netGainPct"] for r in per_level],
                    "viewDependenceIndex": pooled[0]["viewDependenceIndex"],
                    "globalBestSlot": pooled[0]["globalBestSlot"],
                    "flagged": flagged and workload == "W_cull",
                    "rayRestarts": diag.get("rayRestarts"), "cullRestarts": diag.get("cullRestarts"),
                    "duplicateVisible": diag.get("duplicateVisible"),
                    "unionMissing": diag.get("unionMissingTotal"),
                    "unionExtra": diag.get("unionExtraTotal"),
                    "rayHitMismatches": diag.get("rayHitMismatches"),
                    "poses": manifest.get("poses"),
                    "collectionSeconds": manifest.get("collectionSeconds"),
                })
        mismatches = sum(int(r["rayHitMismatches"] or 0) for r in table)

        ranked = [r for r in table if not r["flagged"]]
        winners = [r for r in ranked if r["bestLevelNetGainPct"] >= NET_GAIN_MIN_PCT]
        best_per_workload = {}
        for workload in WORKLOADS:
            candidates = [r for r in ranked if r["workload"] == workload]
            if candidates:
                best_per_workload[workload] = max(candidates, key=lambda r: r["pooledNetGainPct"])

        # ---- report ------------------------------------------------------------
        lines = [f"# {IDEA.name} — Gate 1 rows for variant C", "",
                 f"**Gate:** {GATE}", "",
                 f"mode: {ctx.mode}; params: radius scales {ctx.p['radius_scales']}, "
                 f"{ctx.p['directions']} directions, {ctx.p['rays']}x{ctx.p['rays']} rays, "
                 f"look offsets {ctx.p['look_offsets']}", "",
                 "Net gain = 1 - C_oracle(variant C, restart + duplicate overhead charged) / "
                 "C_globalBest(one structure, whole bunny, no layout overhead; from the whole-view "
                 "baseline over the same poses). Gross = the same without the booked overhead.", "",
                 "| configuration | workload | pooled net % | pooled gross % | best level | best-level net % "
                 "| net % per level | view-dep | flag |",
                 "|---|---|---:|---:|---:|---:|---|---:|---|"]
        for r in table:
            lines.append(f"| {r['config']} | {r['workload']} | {r['pooledNetGainPct']:.3f} | "
                         f"{r['pooledGrossGainPct']:.3f} | {r['bestLevel']} | "
                         f"{r['bestLevelNetGainPct']:.3f} | "
                         f"{', '.join(f'{v:.1f}' for v in r['levelNetGainPct'])} | "
                         f"{r['viewDependenceIndex']:.3f} | "
                         f"{'conservative-test mismatch' if r['flagged'] else ''} |")
        lines += ["", "## Layout overhead and union vs full frustum (per configuration)", "",
                  "| configuration | ray restarts | cull restarts | duplicate visible | union missing "
                  "| union extra | ray hit mismatches | poses | collect s |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for r in table:
            if r["workload"] != "W_ray":
                continue
            lines.append(f"| {r['config']} | {r['rayRestarts']} | {r['cullRestarts']} | "
                         f"{r['duplicateVisible']} | {r['unionMissing']} | {r['unionExtra']} | "
                         f"{r['rayHitMismatches']} | {r['poses']} | {r['collectionSeconds']} |")
        lines += ["", "## Computed result", ""]
        for workload, r in best_per_workload.items():
            lines.append(f"- best configuration for {workload} (pooled net gain): **{r['config']}** "
                         f"at {r['pooledNetGainPct']:.3f} % (best level {r['bestLevel']}: "
                         f"{r['bestLevelNetGainPct']:.3f} %)")
        lines.append(f"- (configuration, workload) rows clearing {NET_GAIN_MIN_PCT:g}% on some level: "
                     f"{len(winners)} of {len(ranked)} ranked ({len(table) - len(ranked)} flagged)")
        tool_outcomes = [o for o in outcomes if not o.get("nothingToLearn")]
        lines.append(f"- C++ tournament: {len(tool_outcomes)} of {len(outcomes)} pairs not NOTHING TO "
                     f"LEARN; recommendation {doc.get('recommendation')}. (Its rule 2 'dropped' marks "
                     f"the worst C configuration only; the cross-variant drop is the parent's.)")
        if missing_rows:
            lines += ["", "## Missing rows", *(f"- {m}" for m in missing_rows)]

        # T x T x S cell maps for the best configuration of each workload.
        maps: List[str] = []
        for workload, r in best_per_workload.items():
            labels = labels_by_variant.get(r["config"], [])
            maps += [f"### {r['config']} (best for {workload})", "", "```",
                     *cell_maps(Path(ctx.out["config_dirs"][r["config"]]), r["tiles"], r["slices"], labels),
                     "```", ""]
        (ctx.stage_dir / "cell_maps.md").write_text("# Cell winner maps\n\n" + "\n".join(maps),
                                                    encoding="utf-8")
        lines += ["", "Cell winner maps (T x T x S, per depth level): `cell_maps.md`."]

        report = ctx.stage_dir / "gate1_summary.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        (ctx.stage_dir / "gate1_rows.json").write_text(json.dumps(
            {"gate": GATE, "rows": table, "missingRows": missing_rows,
             "bestPerWorkload": best_per_workload, "rayHitMismatches": mismatches}, indent=2),
            encoding="utf-8")
        print(report.read_text(encoding="utf-8"), flush=True)

        for workload, r in best_per_workload.items():
            ctx.metrics[f"bestPooledNetGainPct_{workload}"] = round(r["pooledNetGainPct"], 4)
            ctx.metrics[f"bestLevelNetGainPct_{workload}"] = round(
                max(x["bestLevelNetGainPct"] for x in ranked if x["workload"] == workload), 4)
        ctx.metrics["rowsComplete"] = len(table)
        ctx.metrics["rowsExpected"] = 2 * len(cfgs)
        ctx.metrics["unionMissingTotal"] = sum(int(r["unionMissing"] or 0) for r in table
                                               if r["workload"] == "W_ray")

        rel = report.relative_to(ctx.root).as_posix()
        if missing_rows:
            raise Incomplete(f"Gate 1 rows missing: {missing_rows}")
        if mismatches:
            raise fc.StepFailed(f"{mismatches} ray segments where slots disagreed on the closest hit")
        best_txt = "; ".join(f"{w}: {r['config']} pooled {r['pooledNetGainPct']:.2f}% "
                             f"(best level {r['bestLevelNetGainPct']:.2f}%)"
                             for w, r in best_per_workload.items())
        result = GATE_SPEC.evaluate([
            {"unit": f"{r['config']}/{r['workload']}", "bestLevelNetGainPct": r["bestLevelNetGainPct"]}
            for r in ranked])
        if result.verdict == "PASS":
            note = (f"rows complete ({len(table)}/{2 * len(cfgs)}); {len(winners)} (configuration, "
                    f"workload) rows clear {NET_GAIN_MIN_PCT:g}% on a level; best {best_txt}")
        else:
            note = (f"rows complete ({len(table)}/{2 * len(cfgs)}); NOTHING TO LEARN: no "
                    f"configuration clears {NET_GAIN_MIN_PCT:g}% net gain on any level of either "
                    f"workload once restarts and duplicates are charged; best {best_txt}")
        return ctx.decide_gate(result, report=rel, note=note)
    return Stage(name, fn, "completeness, flags, per-configuration table, cell maps, verdict")


# Over the RANKED (configuration, workload) rows: flagged 'conservative-test
# mismatch' rows are excluded before ranking, as the declared gate says, so the
# row count can legitimately be below 24 (missing rows end INCOMPLETE earlier).
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=1, unit="configuration x workload",
    criteria=(Criterion("bestLevelNetGainPct", ">=", NET_GAIN_MIN_PCT),),
    quantifier_phrase="PASS when at least one (configuration, workload)",
    min_units=1, min_seeds_full=1,
    baseline="whole-view global best over the same poses and bucket")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(look_offsets="0", look_azimuths=4, seed=1337, tiles="2,4", slices="2,3,4",
                    spacings="uniform,log", threads=0),
        full=dict(radius_scales="0.4,0.6,1,2,4,8", directions=1024, rays=64),
        quick=dict(radius_scales="0.4,8", directions=16, rays=16),
    ),
    stages=[layout_tests_stage(), collect_stage(), tournament_stage(), decision_stage()],
)

if __name__ == "__main__":
    PIPE.main()
