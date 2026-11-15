"""
Idea 132 - the bucket answer table: idea 73's direction x distance-band keying used as an answer cache in front of the
networks of ideas 56, 100 and 106. Each bucket stores one precomputed answer (the candidate with the lowest mean measured
cost over the bucket's TRAINING views, among the answers the network gave there); at frame time a lookup serves it and no
network runs.
Plan: .ignore/implementation/plan_bucket_answer_table.md (sections 2 to 4). The gate is PROPOSED [ambigious] [need revision];
the owner confirms it before any run.

Stages:
    source    the pins (this idea's core, idea 73's and idea 65's keying code, the three host states), read, not re-run
    tables    per network: the per-view cost tables (bucket_answer_core.read_cost_table contract), copied in canonical form
    keys      per table: idea 73's key of every view (cell x band)
    fill      per table: the bucket answers from TRAINING views, empty buckets filled (nearest same band, else constant)
    guard     every table must hold at least two distinct answers, else FAIL (the constant arm would be the result)
    measure   held-out views: bucket / every-frame network (bootstrap CI), bucket / constant, bucket / oracle, fidelity
    timing    NOT IMPLEMENTED: the lookup's decision time against the network's inference (needs this idea's timed tool)
    summary   gate_summary.md and the PASS/FAIL decision (GateSpec, one row per network mesh)

Only the counted part is built here. The timed metrics of ideas 100 and 106 and the A/A control are declared, not run, so the
flow ends INCOMPLETE at `timing`. The export of the per-view cost tables from the host runs is not built either; the tables
stage ends INCOMPLETE until those files exist.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import functools
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import bucket_answer_core as Q  # noqa: E402  (this idea's tables, keys, fill, guard, scoring, bootstrap)
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "bucket_answer.json").read_text(encoding="utf-8"))
GATE = CFG["gate"]
CRIT = CFG["criteria"]
GATE_SPEC = GateSpec(
    quantifier="every",
    unit="network x mesh",
    criteria=(Criterion("ratio_vs_network", "<=", float(CRIT["ratio_vs_network_max"])),
              Criterion("ci_upper", "<=", float(CRIT["ci_upper_max"])),
              Criterion("decision_fraction", "<=", float(CRIT["decision_fraction_max"]))),
    quantifier_phrase=CFG["quantifier_phrase"],
    baseline="the every-frame network's own answer on the same held-out views",
    model_scored=True,  # the answers are the host networks' recorded predictions
    notes="PROPOSED [ambigious] [need revision]; the timed criterion is INCOMPLETE until the timing stage exists.",
)


def _rel(ctx: Context, path: Any) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def _digests() -> Dict[str, str]:
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in CFG["pins"]}


def _pin_check() -> None:
    """Every pin must be recorded (empty = INCOMPLETE: pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in CFG["pins"].items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/bucket_answer.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in CFG["pins"].items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def guarded(fn: Any) -> Any:
    """A stage body: bad input files and shapes end the run as ERROR (StepFailed) with the reason, not as a crash."""
    @functools.wraps(fn)
    def inner(ctx: Context):
        try:
            return fn(ctx)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise fc.StepFailed(f"{type(exc).__name__}: {exc}") from exc
    return inner


def _load_table(ctx: Context, unit: str) -> Dict[str, np.ndarray]:
    return Q.read_cost_table(ctx.root / ctx.out["units"][unit]["table"])


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check()
        problem = Q.keys_module().cell_source_problem()
        if problem:
            raise Incomplete(f"idea 73's cell indexing is not pinned: {problem}")
        print(f"  pins checked: {len(CFG['pins'])} files (this idea's core, idea 73's and 65's keying, three host states)")
        return {"pins": sorted(CFG["pins"])}
    return Stage("source", guarded(fn), "the pins, read, not re-run: this idea's core, idea 73's and 65's keying, host states")


def tables_stage() -> Stage:
    """Per network: every cost table of its mesh count, read and checked, copied in canonical form to this stage."""
    def fn(ctx: Context):
        units: Dict[str, Any] = {}
        for net, spec in ctx.p["cost_tables"].items():
            root = fc.REPO / spec["root"]
            files = sorted(root.glob("*.npz")) if root.is_dir() else []
            if len(files) != int(spec["meshes"]):
                raise Incomplete(f"{net}: {len(files)} cost table(s) in {spec['root']}, expected {spec['meshes']}; the export of "
                                 f"per-view candidate costs from that idea's run is not built yet")
            for path in files:
                unit = f"{net}/{path.stem}"
                table = Q.read_cost_table(path)
                out = ctx.stage_dir / f"{net}__{path.stem}.npz"
                np.savez(out, **table)
                units[unit] = {"table": _rel(ctx, out), "source_sha256": fc.sha256_file(path),
                               "views": int(table["view"].shape[0]),
                               "train_views": int(np.count_nonzero(table["split"] == "train")),
                               "heldout_views": int(np.count_nonzero(table["split"] == "heldout")),
                               "candidates": int(table["costs"].shape[1])}
        print(f"  {len(units)} cost table(s) read and checked")
        return {"units": units, "order": sorted(units)}
    return Stage("tables", guarded(fn), "per network mesh: the per-view cost table, checked (train and held-out views both present)")


def keys_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for unit in ctx.out["order"]:
            table = _load_table(ctx, unit)
            keys = Q.view_keys(table, ctx.p["key_mode"])
            count = Q.n_keys(ctx.p["key_mode"])
            folder = ctx.stage_dir / unit.replace("/", "__")
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "keys.npz"
            np.savez(path, keys=keys)
            train = np.bincount(keys[table["split"] == "train"], minlength=count)
            out[unit] = {"keys": _rel(ctx, path), "buckets": count, "train_views_per_bucket_max": int(train.max()),
                         "empty_training_buckets": int(np.count_nonzero(train == 0))}
        return {"keys": out}
    return Stage("keys", guarded(fn), "idea 73's cell x band key of every view (no random draw)")


def fill_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for unit in ctx.out["order"]:
            table = _load_table(ctx, unit)
            keys = np.load(ctx.root / ctx.out["keys"][unit]["keys"])["keys"]
            count = Q.n_keys(ctx.p["key_mode"])
            raw = Q.fill_bucket_answers(keys, table["split"], table["network_answer"], table["costs"], count)
            const = Q.constant_answer(table["split"], table["costs"])
            answers, source = Q.fill_empty(raw, const, ctx.p["key_mode"])
            folder = ctx.stage_dir / unit.replace("/", "__")
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "bucket_answers.npz"
            np.savez(path, answers=answers, source=source, constant=np.int64(const))
            out[unit] = {"answers": _rel(ctx, path), "constant": const,
                         "filled_from_training": int(np.count_nonzero(source == 0)),
                         "filled_nearest": int(np.count_nonzero(source == 1)),
                         "filled_constant": int(np.count_nonzero(source == 2)),
                         "distinct_answers": int(np.unique(answers).size)}
        return {"fill": out}
    return Stage("fill", guarded(fn), "per bucket: the answer with the lowest mean cost over its TRAINING views only")


def guard_stage() -> Stage:
    """A degenerate table (one answer in every bucket) is the constant arm itself: it is not scored, the flow ends FAIL."""
    def fn(ctx: Context):
        report: Dict[str, bool] = {}
        for unit in ctx.out["order"]:
            answers = np.load(ctx.root / ctx.out["fill"][unit]["answers"])["answers"]
            report[unit] = Q.degenerate(answers)
        path = ctx.stage_dir / "guard_report.json"
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        bad = sorted(u for u, flag in report.items() if flag)
        if bad:
            raise GateFailed("degenerate table, not scored (one answer in every bucket, the constant arm is the result): "
                             + ", ".join(bad))
        return {"guard_report": _rel(ctx, path), "units_checked": len(report)}
    return Stage("guard", guarded(fn), "every table holds at least two distinct answers, else FAIL before scoring")


def measure_stage() -> Stage:
    """Held-out views only. The bootstrap resamples held-out views (seed fixed); the constant and oracle arms are reported."""
    def fn(ctx: Context):
        measured: Dict[str, Any] = {}
        for unit in ctx.out["order"]:
            table = _load_table(ctx, unit)
            keys = np.load(ctx.root / ctx.out["keys"][unit]["keys"])["keys"]
            fill = np.load(ctx.root / ctx.out["fill"][unit]["answers"])
            metrics = Q.measure_unit(table, keys, fill["answers"], int(fill["constant"]),
                                     int(ctx.p["bootstrap_resamples"]), int(ctx.p["bootstrap_seed"]))
            measured[unit] = metrics
        path = ctx.stage_dir / "measure.json"
        path.write_text(json.dumps(measured, indent=2), encoding="utf-8")
        csv_path = ctx.stage_dir / "measure.csv"
        cols = ["unit", *next(iter(measured.values())).keys()] if measured else ["unit"]
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for unit, m in measured.items():
                w.writerow({"unit": unit, **m})
        return {"measure": _rel(ctx, path), "measure_csv": _rel(ctx, csv_path), "units": sorted(measured)}
    return Stage("measure", guarded(fn), "held-out views: bucket vs every-frame network (bootstrap CI), vs constant, vs oracle")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        raise Incomplete("stage 'timing' not implemented yet: the lookup's decision time against the network's inference "
                         "needs this idea's timed tool (cpp/ not built); the A/A control is part of it")
    return Stage("timing", fn, "NOT IMPLEMENTED: per-frame decision time (lookup) vs the network's inference, and the A/A control")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        measured = json.loads((ctx.root / ctx.out["measure"]).read_text(encoding="utf-8"))
        timed = ctx.out.get("decision_fraction", {})
        rows = [Q.gate_row(unit, m, float(timed.get(unit, float("nan")))) for unit, m in measured.items()]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))

        def f(v: Any) -> str:
            return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"

        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "",
                 f"Gate status: {CFG['gate_status']}. Decision: {result.verdict}, {result.passed}/{result.total} units pass "
                 f"({result.detail}).", "",
                 "## Gate: bucket / every-frame network, per network mesh", "",
                 "| unit | bucket / network | CI upper | decision fraction | gate |", "|---|---:|---:|---:|---|"]
        for row in rows:
            word = "pass" if GATE_SPEC.unit_passes(row) else "fail"
            lines.append(f"| {row['unit']} | {f(row['ratio_vs_network'])} | {f(row['ci_upper'])} | "
                         f"{f(row['decision_fraction'])} | {word} |")
        lines += ["", "## Reported, never gated", "",
                  "| unit | CI lower | bucket / constant (single global answer) | bucket / oracle | fidelity | "
                  "non-constant buckets | distinct answers | held-out views | filled buckets |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for unit, m in measured.items():
            lines.append(f"| {unit} | {f(m['ci_lower'])} | {f(m['ratio_vs_constant'])} | {f(m['ratio_vs_oracle'])} | "
                         f"{f(m['fidelity'])} | {f(m['nonconstant_bucket_share'])} | {m['distinct_answers']} | "
                         f"{m['heldout_views']} | {m['filled_buckets']} / {m['buckets']} |")
        lines += ["", "## What this does not say", "",
                  "- The gate is PROPOSED and [ambigious] [need revision]; the owner confirms it before any run.",
                  "- Counted cost only. The lookup's time, the A/A control and memory are not measured here.",
                  "- A bucket answer chosen by mean cost can be wrong for single views inside the bucket; fidelity is reported.",
                  "- Each unit is one seed of its host; the gate's worst-of-3-seeds rule is not applied.",
                  "- Quick runs use one table and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report))
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per network mesh)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256=_digests(), key_mode=CFG["key_mode"],
                bootstrap_resamples=int(CFG["bootstrap_resamples"]), bootstrap_seed=int(CFG["bootstrap_seed"])),
    full=dict(cost_tables=CFG["cost_tables"], expected_units=sum(int(s["meshes"]) for s in CFG["cost_tables"].values())),
    quick=dict(cost_tables=CFG["quick_cost_tables"], expected_units=1),
)

STAGES = [source_stage(), tables_stage(), keys_stage(), fill_stage(), guard_stage(), measure_stage(), timing_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
