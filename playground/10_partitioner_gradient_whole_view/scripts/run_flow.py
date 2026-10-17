"""
Idea 10 — partitioner gradient, variant A ("the cell IS the whole view"), Gate 1.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]

The flow, in order:

  01_collect        nosp_partitioner_gradient --variant whole-view --workload both
                    (shared factory S.partitioner_gradient; ideas 11/12 reuse it)
  02_tournament     nosp_partitioner_gradient --tournament <dir> --out <stage> -> tournament.md/json
  03_plots          scripts/plot_partitioner_gradient.py -> gradient maps and tables
  04_gate1_decision the ONE stage that decides: applies the declared Gate 1 rules to the
                    tournament's computed outcome and returns ctx.decide(...)

Gate 1 (declared before results — see README.md, rule 4 of PLAYGROUND_RULES.md):

  variant A has complete rows for both workloads (W_ray, W_cull) AND its net oracle
  gain 1 - C_oracle(with overhead) / C_globalBest >= 1 % on at least one depth level
  in at least one workload; otherwise the variant is NOTHING TO LEARN on that
  workload and the idea is a recorded FAIL (exit 4), never an ERROR

Where the decision's numbers come from
--------------------------------------
`02_tournament` publishes the C++ tournament (`tournament.md`, and a `tournament.json`
carrying `rows`, `outcomes`, `recommendation` and `allNothingToLearn` — the computed
rules). `04_gate1_decision` takes those computed rules as the decision, and independently
recomputes all four Gate 1 quantities from the measured `cells.csv` / `costs.csv` /
`bucket_table.json`; every pair is compared and any disagreement is recorded in
`gate1_rules.json`, printed, and reported in the verdict detail. When the tournament JSON
carries no usable rules the recomputation decides, and that is recorded too. Nothing is
fabricated: both routes are measurements, and one verifies the other.

The rules are computed, not judged (parent plan `plan_partitioner_gradient.md`, Stage 2
Item 5):
  1. a (variant, workload) pair is NOTHING TO LEARN when its net oracle gain is
     < NET_GAIN_MIN on EVERY depth level;
  2. per workload the variant with the lowest pooled net oracle gain is dropped
     (not applicable while the tournament has a single entrant, as here);
  3. a variant dropped under both workloads is closed with its numbers recorded;
  4. the workload whose best surviving variant has the higher pooled net gain is the
     recommendation;
  5. if every pair is NOTHING TO LEARN the report says so plainly and the idea closes
     as a negative result.

`scripts/plot_partitioner_gradient.py` is imported as a library for its table readers:
it validates the tool CSVs' column names at run time and raises `TableError`, which this
flow converts into a loud `fc.StepFailed` (never a silent pass).
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
sys.path.insert(0, str(IDEA / "scripts"))
import flow_common as fc  # noqa: E402
import plot_partitioner_gradient as pg  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Params, Pipeline, Stage  # noqa: E402

VARIANT = "whole-view"
WORKLOAD = "both"
WORKLOADS: Tuple[str, ...] = pg.WORKLOADS

NET_GAIN_MIN = 0.01          # rule 1: below 1 % on every level -> NOTHING TO LEARN
FLAT_TOLERANCE = 0.005       # flat share: oracle beats global best by less than 0.5 %
CONSISTENCY_TOL = 1e-6       # relative tolerance between two ways of measuring one number
AGREEMENT_TOL = 1e-4         # tolerance when comparing against the C++ tournament

# Gate RE-DECLARED 2026-10-17 (owner decision, rule 4; todo `playground-full-rerun-idea-10`):
# the old gate passed on the BEST depth level of one workload (W_cull 5.02 %) while that
# workload's POOLED gain was 0.84 % -- the best of several levels, with no
# multiple-comparison correction. The gate now decides on the pooled net gain; the
# best level and the C++ tournament's survival verdict stay reported.
GATE = ("Gate 1: variant A (whole-view) has complete rows for both workloads "
        "(W_ray, W_cull) and its POOLED net oracle gain 1 - C_oracle(with overhead)/C_globalBest "
        f">= {NET_GAIN_MIN:.0%} in at least one workload (best depth level reported, not gated); "
        "otherwise a recorded FAIL (exit 4), never an ERROR")

EXE = fc.BIN / S.GRADIENT_BIN
COLLECTION_FILES = ("manifest.json", "bucket_table.json", "cells.csv", "costs.csv")


def _json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise fc.StepFailed(f"{what}: cannot read {path}: {exc}") from exc


def _as_fraction(value: Any, key: str) -> Optional[float]:
    """A gain value as a fraction. A key that says pct/percent is a percentage."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    percent = "pct" in key or "percent" in key or abs(number) > 1.5
    return number / 100.0 if percent else number


# -- 02 tournament ---------------------------------------------------------------

def tournament_stage(name: str = "tournament",
                     dirs: Optional[Callable[[Context], Sequence[Path]]] = None) -> Stage:
    """Run `nosp_partitioner_gradient --tournament <DIR> [...] --out <stage_dir>`.

    `dirs(ctx) -> sequence of dirs` defaults to the single collection directory this
    flow collected; a future flow holding variants A+B+C passes its own list.
    """
    def fn(ctx: Context):
        S.gradient_preflight(ctx, name, flags=("--tournament", "--out"), exe=EXE)
        inputs = [Path(d) for d in (dirs(ctx) if dirs else [ctx.out["dataset"]])]
        missing = [str(d) for d in inputs if not d.is_dir()]
        if not missing:
            missing = [f"{d}{os.sep}{f}" for d in inputs for f in COLLECTION_FILES
                       if not (d / f).is_file()]
        if missing:
            raise fc.StepFailed(f"{name}: collection input incomplete: {missing}")
        cmd = [EXE, "--tournament", *inputs, "--out", ctx.stage_dir]
        proc = fc.run(cmd, log=ctx.stage_dir / "tournament.log")
        json_path = ctx.stage_dir / "tournament.json"
        md_path = ctx.stage_dir / "tournament.md"
        report = _json(json_path, name) if json_path.is_file() else {}
        if not md_path.is_file() and not report:
            raise fc.StepFailed(
                f"{name}: {EXE.name} exited {proc.returncode} but wrote neither tournament.md "
                f"nor tournament.json into {ctx.stage_dir}; command: "
                f"{' '.join(str(c) for c in cmd)}")
        print("----- tournament.md -----\n"
              + (md_path.read_text(encoding="utf-8") if md_path.is_file() else "(none)")
              + "\n-------------------------", flush=True)
        return {"tournament_json": str(json_path), "tournament_md": str(md_path),
                "tournament": report}
    return Stage(name, fn, "nosp_partitioner_gradient --tournament -> tournament.md/json")


# -- 03 plots --------------------------------------------------------------------

def _has_matplotlib(python: Path) -> bool:
    try:
        proc = subprocess.run([str(python), "-c", "import matplotlib"], capture_output=True)
    except OSError:
        return False
    return proc.returncode == 0


def plots_stage(name: str = "plots") -> Stage:
    """Gradient maps. The training venv may lack matplotlib, in which case the script
    degrades to text tables/CSV/Markdown and says so (never a crash); set NOSP_PLOT_PY
    to an interpreter that has matplotlib to get the PNGs."""
    def fn(ctx: Context):
        script = ctx.idea / "scripts" / "plot_partitioner_gradient.py"
        python = fc.PY
        if not _has_matplotlib(python):
            print(f"  NOTICE: matplotlib is not importable in {python}; the plot script will "
                  f"write the text tables, CSV and Markdown only", flush=True)
            alternative = os.environ.get("NOSP_PLOT_PY")
            if alternative and _has_matplotlib(Path(alternative)):
                print(f"  NOSP_PLOT_PY={alternative} has matplotlib; using it for the PNG maps",
                      flush=True)
                python = Path(alternative)
        fc.run([python, script, ctx.out["dataset"], "--out", ctx.stage_dir],
               log=ctx.stage_dir / "plots.log")
        status_path = ctx.stage_dir / "plots_status.json"
        if not status_path.is_file():
            raise fc.StepFailed(f"{name}: {script.name} wrote no plots_status.json into "
                                f"{ctx.stage_dir}")
        status = _json(status_path, name)
        print(f"  plots: {len(status.get('files', []))} files, "
              f"png={'yes' if status.get('png') else 'no'}"
              + (f" ({status['png_skipped_reason']})" if status.get("png_skipped_reason") else ""),
              flush=True)
        return {"plots_status": str(status_path), "plots_png": bool(status.get("png")),
                "plots_report": str(ctx.stage_dir / "gradient_summary.md")}
    return Stage(name, fn, "scripts/plot_partitioner_gradient.py -> gradient maps + tables")


# -- 04 Gate 1 measurement, rules, decision --------------------------------------

def _read_tables(directory: Path) -> Dict[str, Any]:
    try:
        return {"cells": pg.read_cells(directory), "costs": pg.read_costs(directory),
                "bucket": pg.read_bucket_table(directory),
                "manifest": pg.read_manifest(directory)}
    except pg.TableError as exc:
        raise fc.StepFailed(f"gate1_decision: {exc}") from exc


def _overhead_by_pose(costs: Sequence[pg.Cost], workload: str
                      ) -> Tuple[Dict[Tuple[int, int, int], float], List[str]]:
    """Layout dispatch overhead per (depthLevel, poseId, cell), charged once per pose.

    `costs.csv` carries the overhead on every slot row because it belongs to the layout,
    not to the structure. Rows that disagree are reported and the largest value is used
    (conservative: more overhead can only lower the net gain).
    """
    seen: Dict[Tuple[int, int, int], set] = defaultdict(set)
    for cost in costs:
        if cost.workload == workload:
            seen[(cost.level, cost.pose, cost.cell)].add(
                (cost.overheadNodeTests, cost.overheadObjectTests))
    warnings = [f"overhead differs between slots at level {k[0]} pose {k[1]}: {sorted(v)}"
                for k, v in sorted(seen.items()) if len(v) > 1]
    return {key: float(max(v[0] for v in vals) + max(v[1] for v in vals))
            for key, vals in seen.items()}, warnings


def _slot_totals(costs: Sequence[pg.Cost], workload: str) -> Dict[Tuple[int, int, int], Dict[int, float]]:
    cells: Dict[Tuple[int, int, int], Dict[int, float]] = defaultdict(dict)
    for cost in costs:
        if cost.workload == workload:
            cells[(cost.level, cost.pose, cost.cell)][cost.slot] = cost.composite
    return dict(cells)


def measure(directory: Path) -> Dict[str, Any]:
    """Recompute every Gate 1 quantity from the measured tables (no judgement)."""
    tables = _read_tables(directory)
    cells: List[pg.Cell] = tables["cells"]
    costs: List[pg.Cost] = tables["costs"]
    bucket = tables["bucket"]
    warnings: List[str] = []

    present = sorted({c.workload for c in cells})
    levels: Dict[str, List[int]] = {w: sorted({c.level for c in cells if c.workload == w})
                                    for w in present}
    slots = sorted({c.slot for c in costs} or {c.winner for c in cells})

    rows_complete = set(present) == set(WORKLOADS)
    reasons: List[str] = []
    if not rows_complete:
        reasons.append(f"workloads present: {present}; both {list(WORKLOADS)} are required")
    if present and len({tuple(levels[w]) for w in present}) != 1:
        rows_complete = False
        reasons.append(f"depth levels differ between workloads: "
                       f"{ {w: levels[w] for w in present} }")
    keys = Counter((c.workload, c.level, c.pose, c.cell) for c in cells)
    duplicates = [k for k, n in keys.items() if n > 1]
    if duplicates:
        rows_complete = False
        reasons.append(f"{len(duplicates)} duplicated (workload, level, poseId, cell) cell rows")
    for workload in present:
        per_cell = Counter((c.level, c.pose, c.cell) for c in costs if c.workload == workload)
        if per_cell and len(set(per_cell.values())) != 1:
            rows_complete = False
            reasons.append(f"{workload}: {sorted(set(per_cell.values()))} cost rows per "
                           f"(level, pose, cell) - inconsistent slot count")
        elif per_cell and len(slots) != min(per_cell.values()):
            rows_complete = False
            reasons.append(f"{workload}: {min(per_cell.values())} cost rows per cell but "
                           f"{len(slots)} slots (missing slot rows)")

    per_level: List[Dict[str, Any]] = []
    pooled: Dict[str, Dict[str, Any]] = {}
    nothing_to_learn: Dict[str, bool] = {}
    for workload in present:
        overhead, overhead_warnings = _overhead_by_pose(costs, workload)
        warnings += [f"{workload}: {w}" for w in overhead_warnings]
        by_cell = _slot_totals(costs, workload)
        slot_sums: Dict[int, float] = defaultdict(float)
        for values in by_cell.values():
            for slot, value in values.items():
                slot_sums[slot] += value
        computed_best = min(sorted(slot_sums), key=lambda s: slot_sums[s]) if slot_sums else None
        reported_best = {c.globalBestSlot for c in cells
                         if c.workload == workload and c.globalBestSlot is not None}
        if len(reported_best) > 1:
            warnings.append(f"{workload}: cells.csv reports several globalBestSlot values "
                            f"{sorted(reported_best)}; using the computed argmin {computed_best}")
        best_slot = (next(iter(reported_best)) if len(reported_best) == 1 else computed_best)
        if len(reported_best) == 1 and computed_best is not None and reported_best != {computed_best}:
            warnings.append(f"{workload}: cells.csv globalBestSlot {sorted(reported_best)} != "
                            f"computed argmin over composite sums {computed_best}")
        mismatched_oracle = 0
        for level in levels[workload]:
            rows = [c for c in cells if c.workload == workload and c.level == level]
            oracle = 0.0
            best = 0.0
            extra = 0.0
            flat = 0
            for c in rows:
                key = (level, c.pose, c.cell)
                values = by_cell.get(key, {})
                over = overhead.get(key, 0.0)
                # cells.csv leaves the global-best columns blank: the global best is a
                # dataset-wide quantity, so fall back to the composite of that slot.
                best_here = c.globalBestCost if c.globalBestCost is not None else (
                    values.get(best_slot) if best_slot is not None else None)
                oracle += c.oracleCost
                extra += over
                if best_here is not None:
                    best += best_here
                    if best_here > 0 and (best_here - c.oracleCost) / best_here < FLAT_TOLERANCE:
                        flat += 1
                if values and abs(min(values.values()) - c.oracleCost) > CONSISTENCY_TOL * max(
                        1.0, abs(c.oracleCost)):
                    mismatched_oracle += 1
            net = 1.0 - (oracle + extra) / best if best > 0 else float("nan")
            vdi = (sum(1 for c in rows if c.winner != best_slot) / len(rows)
                   if best_slot is not None else float("nan"))
            per_level.append({
                "workload": workload, "level": level, "cells": len(rows),
                "oracleCost": oracle, "overheadCost": extra, "globalBestCost": best,
                "netOracleGain": net, "netOracleGainPct": 100.0 * net,
                "viewDependenceIndex": vdi, "flatShare": flat / len(rows),
                "globalBestSlot": best_slot, "winnerSlots": sorted({c.winner for c in rows})})
        if mismatched_oracle:
            warnings.append(f"{workload}: {mismatched_oracle} cell(s) where cells.csv oracleCost "
                            f"differs from the smallest costs.csv composite")
        rows_here = [r for r in per_level if r["workload"] == workload]
        oracle_sum = sum(r["oracleCost"] for r in rows_here)
        extra_sum = sum(r["overheadCost"] for r in rows_here)
        best_sum = sum(r["globalBestCost"] for r in rows_here)
        cell_sum = sum(r["cells"] for r in rows_here)
        pooled[workload] = {
            "workload": workload, "levels": len(rows_here), "cells": cell_sum,
            "netOracleGain": (1.0 - (oracle_sum + extra_sum) / best_sum
                              if best_sum > 0 else float("nan")),
            "viewDependenceIndex": sum(r["viewDependenceIndex"] * r["cells"] for r in rows_here)
                                   / max(1, cell_sum),
            "flatShare": sum(r["flatShare"] * r["cells"] for r in rows_here) / max(1, cell_sum),
            "globalBestSlot": rows_here[0]["globalBestSlot"] if rows_here else None}
        pooled[workload]["netOracleGainPct"] = 100.0 * pooled[workload]["netOracleGain"]
        nothing_to_learn[workload] = bool(rows_here) and all(
            r["netOracleGain"] < NET_GAIN_MIN for r in rows_here)

    return {"directory": directory, "present": present, "levels": levels, "bucket": bucket,
            "perLevel": per_level, "pooled": pooled, "rowsComplete": rows_complete,
            "incompleteReasons": reasons, "warnings": warnings,
            "nothingToLearn": nothing_to_learn,
            "memoryBytes": pg.bucket_memory_bytes(bucket), "cellRows": len(cells),
            "costRows": len(costs), "slots": slots}


def tournament_rules(doc: Any) -> Dict[str, Any]:
    """The tournament's own computed rules out of tournament.json, when it carries them.

    The real tool publishes `outcomes` (per variant x workload: pooledNetGainPct,
    nothingToLearn, dropped), `recommendation` and `allNothingToLearn`; the reader is
    tolerant about key names so a schema tweak degrades to the flow's recomputation
    instead of crashing.
    """
    result: Dict[str, Any] = {"available": False, "outcomes": [], "recommendation": None,
                              "allNothingToLearn": None, "pooledNetGain": {}}
    if not isinstance(doc, dict):
        return result
    raw = doc.get("outcomes")
    if not isinstance(raw, list):
        raw = [node for node in pg.iter_dicts(doc)
               if any("nothingtolearn" in pg.normalize_key(k) for k in node)]
    for node in raw:
        if not isinstance(node, dict):
            continue
        flat = {pg.normalize_key(k): v for k, v in node.items()}
        try:
            workload = pg.normalize_workload(flat.get("workload"))
        except pg.TableError:
            continue
        gain = None
        for key in ("poolednetgainpct", "poolednetgain", "netgainpct", "netgain"):
            if key in flat:
                gain = _as_fraction(flat[key], key)
                if gain is not None:
                    break
        ntl = flat.get("nothingtolearn")
        dropped = flat.get("dropped")
        result["outcomes"].append({
            "variant": flat.get("variant"), "workload": workload, "pooledNetGain": gain,
            "nothingToLearn": ntl if isinstance(ntl, bool) else None,
            "dropped": dropped if isinstance(dropped, bool) else None})
        if gain is not None:
            result["pooledNetGain"][workload] = gain
    try:
        recommendation = pg.normalize_workload(doc.get("recommendation"))
    except pg.TableError:
        recommendation = None
    result["recommendation"] = recommendation
    flag = doc.get("allNothingToLearn")
    result["allNothingToLearn"] = flag if isinstance(flag, bool) else None
    result["available"] = bool(result["outcomes"])
    return result


def cross_check(doc: Any, measured: Dict[str, Any]) -> Dict[str, Any]:
    """Compare the flow's recomputation against the tournament's published table."""
    if not isinstance(doc, dict):
        return {"status": "not_available", "note": "no tournament.json was read"}
    rows = doc.get("rows") if isinstance(doc.get("rows"), list) else None
    if not rows:
        return {"status": "not_available",
                "note": "tournament.json carries no rows list; the flow's recomputation is used"}
    published: Dict[str, Dict[Any, Dict[str, float]]] = defaultdict(dict)
    for node in rows:
        if not isinstance(node, dict):
            continue
        flat = {pg.normalize_key(k): v for k, v in node.items()}
        try:
            workload = pg.normalize_workload(flat.get("workload"))
        except pg.TableError:
            continue
        level = flat.get("depthlevel")
        if isinstance(level, bool) or not isinstance(level, (int, float)):
            continue
        entry = {}
        for key in ("netgainpct", "grossgainpct", "viewdependenceindex", "flatshare"):
            if key in flat:
                value = _as_fraction(flat[key], key) if "gain" in key else flat[key]
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    entry[key] = float(value)
        for key in ("globalbestslot", "memorybytes", "oraclecost", "globalbestcost"):
            value = flat.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                entry[key] = float(value)
        if entry:
            published[workload][int(level)] = entry
    if not published:
        return {"status": "not_available", "note": "tournament rows had no comparable fields"}

    diffs: Dict[str, float] = {}
    for row in measured["perLevel"]:
        entry = published.get(row["workload"], {}).get(row["level"])
        if not entry:
            continue
        # Only net gain and the global-best slot are per level in the tool's rows: it
        # repeats the WORKLOAD-WIDE view-dependence index and flat share in every level
        # row, so those two are compared on the pooled row below.
        for key, mine in (("netgainpct", row["netOracleGain"]),
                          ("globalbestslot", row["globalBestSlot"])):
            if key in entry and mine is not None and not (isinstance(mine, float)
                                                          and math.isnan(mine)):
                diffs[f"{row['workload']} d{row['level']} {key}"] = abs(entry[key] - float(mine))
    for workload, row in measured["pooled"].items():
        entry = published.get(workload, {}).get(-1)
        if not entry:
            continue
        for key, mine in (("netgainpct", row["netOracleGain"]),
                          ("viewdependenceindex", row["viewDependenceIndex"]),
                          ("flatshare", row["flatShare"])):
            if key in entry and not (isinstance(mine, float) and math.isnan(mine)):
                diffs[f"{workload} pooled {key}"] = abs(entry[key] - float(mine))
        if "memorybytes" in entry and measured["memoryBytes"] is not None:
            diffs[f"{workload} pooled memorybytes"] = abs(entry["memorybytes"]
                                                          - float(measured["memoryBytes"]))
    if not diffs:
        return {"status": "not_available", "pairsFound": sum(len(v) for v in published.values()),
                "note": "tournament rows did not match any measured (workload, level)"}
    worst_key = max(diffs, key=lambda k: diffs[k])
    status = "match" if max(diffs.values()) <= AGREEMENT_TOL else "mismatch"
    return {"status": status, "pairs": len(diffs), "maxAbsDiff": round(max(diffs.values()), 9),
            "worst": worst_key,
            "note": "per-level rows are compared on net gain and global-best slot; the tool "
                    "repeats the workload-wide view-dependence index and flat share in every "
                    "level row, so those are compared on the pooled row",
            "perPairDiff": {k: round(v, 9) for k, v in sorted(diffs.items())}}


def apply_rules(measured: Dict[str, Any]) -> Dict[str, Any]:
    """The five Gate 1 rules computed from the flow's own measurements."""
    nothing_to_learn = measured["nothingToLearn"]
    pooled = measured["pooled"]
    surviving = [w for w in WORKLOADS if w in nothing_to_learn and not nothing_to_learn[w]]
    recommendation = max(surviving, key=lambda w: pooled[w]["netOracleGain"]) if surviving else None
    return {"nothingToLearn": nothing_to_learn,
            # Rule 2 (drop the lowest pooled gain) needs at least two entrants to drop
            # anything; this flow's tournament has exactly one, and the C++ tournament
            # reports dropped=false for it as well.
            "droppedByLowestPooledGain": [],
            "survivingWorkloads": surviving, "recommendedWorkload": recommendation,
            "allNothingToLearn": bool(nothing_to_learn) and all(nothing_to_learn.values())}


def rules_report(measured: Dict[str, Any], rules: Dict[str, Any], tool: Dict[str, Any],
                 check: Dict[str, Any]) -> str:
    pooled = measured["pooled"]
    lines = [f"# {IDEA.name} — Gate 1 tournament ({measured['directory'].name})", "",
             f"collection: `{measured['directory']}`  ",
             f"variant under test: **{VARIANT}** (variant A: the cell is the whole view)  ",
             f"cell rows: {measured['cellRows']}, cost rows: {measured['costRows']}, "
             f"slots: {measured['slots']}  ",
             "runtime memory (summed bucket memory): "
             + (f"{measured['memoryBytes']} bytes" if measured["memoryBytes"] is not None
                else "unavailable (bucket_table.json carries no memory)"),
             "",
             f"**Gate:** {GATE}", "",
             "## The flow's recomputation (cells.csv + costs.csv + bucket_table.json)", "",
             "| workload | depth level | cells | net oracle gain % | view-dependence index | "
             "flat share (<0.5%) | winner slots |",
             "|---|---|---:|---:|---:|---:|---|"]
    for row in measured["perLevel"]:
        lines.append(f"| {VARIANT} | {row['workload']} | {row['level']} | "
                     f"{row['netOracleGainPct']:.6f} | {row['viewDependenceIndex']:.6f} | "
                     f"{row['flatShare']:.6f} | {row['winnerSlots']} |")
    lines += ["", "| workload | pooled net oracle gain % | pooled view-dependence | "
                  "pooled flat share | global-best slot |", "|---|---:|---:|---:|---:|"]
    for workload in WORKLOADS:
        if workload in pooled:
            row = pooled[workload]
            lines.append(f"| {workload} | {row['netOracleGainPct']:.6f} | "
                         f"{row['viewDependenceIndex']:.6f} | {row['flatShare']:.6f} | "
                         f"{row['globalBestSlot']} |")
        else:
            lines.append(f"| {workload} | missing | missing | missing | - |")

    lines += ["", "## Computed rules", ""]
    if tool["available"] or tool["allNothingToLearn"] is not None:
        lines += [f"Source: **the tournament's own computed rules** (`tournament.json`) — "
                  f"verified below by the flow's recomputation.", "",
                  "| variant | workload | pooled net gain % | nothing to learn | dropped |",
                  "|---|---|---:|---|---|"]
        for outcome in tool["outcomes"]:
            gain = outcome["pooledNetGain"]
            lines.append(f"| {outcome['variant'] or VARIANT} | {outcome['workload']} | "
                         f"{'n/a' if gain is None else format(100 * gain, '.6f')} | "
                         f"{outcome['nothingToLearn']} | {outcome['dropped']} |")
        lines += [f"- recommendation: **{tool['recommendation'] or 'none'}**",
                  f"- all pairs nothing to learn: {tool['allNothingToLearn']}", ""]
    else:
        lines += ["Source: **the flow's recomputation** (`tournament.json` carried no usable "
                  "rules).", ""]
    lines += ["The same five rules, recomputed by the flow:", "",
              f"1. NOTHING TO LEARN (net oracle gain < {NET_GAIN_MIN:.0%} on every level): "
              + ", ".join(f"{w}: {'yes' if measured['nothingToLearn'][w] else 'no'}"
                          for w in measured["present"])
              + " — a workload with no rows counts as NOTHING TO LEARN",
              "2. lowest pooled net oracle gain dropped per workload: "
              + (f"not applicable (single entrant: {VARIANT})"
                 if not rules["droppedByLowestPooledGain"]
                 else ", ".join(f"{d['variant']} under {d['workload']} "
                                f"({d['pooledNetOracleGain'] * 100:.6f} %)"
                                for d in rules["droppedByLowestPooledGain"])),
              "3. closed with its numbers recorded: "
              + ("yes — nothing to learn under both workloads"
                 if rules["allNothingToLearn"] else "no"),
              "4. recommended workload: "
              + (f"{rules['recommendedWorkload']} "
                 f"({pooled[rules['recommendedWorkload']]['netOracleGainPct']:.6f} % pooled)"
                 if rules["recommendedWorkload"] else "none (no surviving pair)"),
              f"5. all pairs nothing to learn: {'yes' if rules['allNothingToLearn'] else 'no'}",
              "",
              f"## Row completeness: "
              + ("complete" if measured["rowsComplete"] else "INCOMPLETE"),
              *(f"- {reason}" for reason in measured["incompleteReasons"]),
              "",
              "## Bucket (the entrants the tournament could use)", "",
              "| slot | entrant | name | status | memory (bytes) |", "|---:|---:|---|---|---:|"]
    for entry in measured["bucket"]["slots"]:
        lines.append(f"| {entry['slot']} | {entry.get('entrantId')} | {entry.get('name') or '?'} | "
                     f"{entry.get('status')} | "
                     f"{entry.get('memoryBytes') if entry.get('memoryBytes') is not None else '?'} |")
    if measured["bucket"]["excluded"]:
        lines += ["", f"Excluded entrants ({len(measured['bucket']['excluded'])}, recorded as "
                      f"never labelled and never scored):", ""]
        lines += [f"- {e.get('name') or e.get('entrantId')}: {e.get('status')} — "
                  f"{e.get('reason') or 'no reason given'}" for e in measured["bucket"]["excluded"][:20]]
    lines += ["",
              f"## Agreement with the C++ tournament: {check['status']}"]
    lines += [f"- {k}: {v}" for k, v in check.items() if k not in ("status", "perPairDiff")]
    lines += [f"- {k}: {v}" for k, v in sorted(check.get("perPairDiff", {}).items())]
    lines += [""]
    if measured["warnings"]:
        lines += ["## Measurement warnings", *(f"- {w}" for w in measured["warnings"][:40]), ""]
    return "\n".join(lines) + "\n"


def gate1_decision_stage(name: str = "gate1_decision") -> Stage:
    """The one stage that decides the verdict, from the tournament's computed rules."""
    def fn(ctx: Context):
        directory = Path(ctx.out["dataset"])
        measured = measure(directory)
        tool = tournament_rules(ctx.out.get("tournament"))
        check = cross_check(ctx.out.get("tournament"), measured)
        rules = apply_rules(measured)

        agreement = (check["status"] == "match")
        if tool["available"]:
            surviving = [o["workload"] for o in tool["outcomes"]
                         if o["nothingToLearn"] is False and o["dropped"] is not True]
            source = "tournament.json"
            recommendation = tool["recommendation"]
            all_nothing = bool(tool["allNothingToLearn"])
        elif tool["allNothingToLearn"] is not None:
            surviving, source, recommendation = [], "tournament.json"
            recommendation = tool["recommendation"]
            all_nothing = bool(tool["allNothingToLearn"])
        else:
            surviving, source = rules["survivingWorkloads"], "recomputed"
            recommendation, all_nothing = rules["recommendedWorkload"], rules["allNothingToLearn"]
        passed = len(surviving)

        report = ctx.stage_dir / "gate1_summary.md"
        report.write_text(rules_report(measured, rules, tool, check), encoding="utf-8")
        (ctx.stage_dir / "gate1_rules.json").write_text(json.dumps(
            {"gate": GATE, "variant": VARIANT, "directory": str(directory),
             "rulesSource": source, "thresholds": {"netGainMin": NET_GAIN_MIN,
                                                   "flatTolerance": FLAT_TOLERANCE},
             "rowsComplete": measured["rowsComplete"],
             "incompleteReasons": measured["incompleteReasons"],
             "survivingWorkloads": surviving, "recommendedWorkload": recommendation,
             "allNothingToLearn": all_nothing, "toolRules": tool, "recomputedRules": rules,
             "pooled": measured["pooled"], "perLevel": measured["perLevel"],
             "crossCheck": check, "agreement": agreement,
             "memoryBytes": measured["memoryBytes"], "warnings": measured["warnings"]},
            indent=2), encoding="utf-8")
        print(report.read_text(encoding="utf-8"), flush=True)

        best_level = {}
        for workload in WORKLOADS:
            rows = [r for r in measured["perLevel"] if r["workload"] == workload]
            best_level[workload] = max((r["netOracleGainPct"] for r in rows), default=float("nan"))
        metrics = {
            "netGainPct_pooled_W_ray": measured["pooled"].get("W_ray", {}).get("netOracleGainPct"),
            "netGainPct_pooled_W_cull": measured["pooled"].get("W_cull", {}).get("netOracleGainPct"),
            "netGainPct_bestLevel_W_ray": best_level["W_ray"],
            "netGainPct_bestLevel_W_cull": best_level["W_cull"],
            "viewDependence_pooled_W_ray":
                measured["pooled"].get("W_ray", {}).get("viewDependenceIndex"),
            "viewDependence_pooled_W_cull":
                measured["pooled"].get("W_cull", {}).get("viewDependenceIndex"),
            "flatShare_pooled_W_ray": measured["pooled"].get("W_ray", {}).get("flatShare"),
            "flatShare_pooled_W_cull": measured["pooled"].get("W_cull", {}).get("flatShare"),
        }
        for key, value in metrics.items():
            if value is not None and not (isinstance(value, float) and math.isnan(value)):
                ctx.metrics[key] = round(float(value), 6)
        ctx.metrics["survivingWorkloads"] = passed
        if measured["memoryBytes"] is not None:
            ctx.metrics["bucketMemoryBytes"] = int(measured["memoryBytes"])

        base = (f"variant {VARIANT}: net oracle gain {best_level['W_ray']:.4f} % (best level, "
                f"W_ray) / {best_level['W_cull']:.4f} % (best level, W_cull); pooled "
                f"{measured['pooled'].get('W_ray', {}).get('netOracleGainPct', float('nan')):.4f} % "
                f"/ {measured['pooled'].get('W_cull', {}).get('netOracleGainPct', float('nan')):.4f} %")
        result = GATE_SPEC.evaluate([
            {"unit": w,
             "pooledNetGainPct": measured["pooled"].get(w, {}).get("netOracleGainPct", float("-inf")),
             "rowsComplete": bool(measured["rowsComplete"])}
            for w in WORKLOADS])
        if result.verdict == "PASS":
            note = (f"{base}; surviving: {', '.join(surviving)}; recommended workload "
                    f"{recommendation}; rules from {source}; C++ tournament agreement "
                    f"{check['status']}")
        else:
            reasons = []
            if not measured["rowsComplete"]:
                reasons.append("rows incomplete for both workloads: "
                               + "; ".join(measured["incompleteReasons"]))
            if not passed:
                reasons.append(f"NOTHING TO LEARN: net oracle gain < {NET_GAIN_MIN:.0%} on every "
                               f"depth level of every workload")
            note = f"{base}; " + "; ".join(reasons) + f"; rules from {source}"
        return {**ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note),
                "gate1_summary": str(report),
                "gate1_rules": str(ctx.stage_dir / "gate1_rules.json"),
                "gate1_rules_source": source}
    return Stage(name, fn, "applies the Gate 1 rules to the measurements and decides")


# Gate 1 over the two workloads: a workload survives when the C++ tournament (or the
# recomputed rules) keep it; both workloads' rows must be complete.
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=1, unit="workload",
    criteria=(Criterion("pooledNetGainPct", ">=", 100.0 * NET_GAIN_MIN), Criterion("rowsComplete", ">=", 1)),
    quantifier_phrase="in at least one workload (best depth level reported, not gated);",
    min_units=len(WORKLOADS), min_seeds_full=1,
    baseline="global best single structure (net of dispatch overhead)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    # `variant` and `workload` are in the params on purpose: the stage *names* never
    # change, so without them a different variant would resume on stale collection data.
    params=Params(
        common=dict(variant=VARIANT, workload=WORKLOAD, look_offsets="0", look_azimuths=4,
                    seed=1337),
        full=dict(radius_scales="0.4,0.6,1,2,4,8", directions=1024, rays=64),
        quick=dict(radius_scales="0.4,8", directions=16, rays=16),
    ),
    stages=[
        S.partitioner_gradient(VARIANT, WORKLOAD),
        tournament_stage(),
        plots_stage(),
        gate1_decision_stage(),
    ],
)

if __name__ == "__main__":
    PIPE.main()
