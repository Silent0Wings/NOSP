"""
Idea 132 - the bucket answer table: idea 73's direction x distance-band keying used as an answer cache in front of the
networks of ideas 56, 100 and 106. Each bucket stores one precomputed answer, fitted on its TRAINING views only:
    idea 56 (kind column): the network's own candidate with the lowest mean measured cost over the bucket's training views;
    ideas 100 and 106 (kind mask): a bucket keeps a group or light pair if ANY of its training views keeps it.
At frame time a lookup serves it and no network runs.
Plan: .ignore/implementation/plan_bucket_answer_table.md (sections 2 to 4). The gate is PROPOSED [ambigious] [need revision];
the owner confirms it before any run. Owner decisions (items 37, 39) are in configs/bucket_answer.json (gate_note).

Stages:
    source    the pins (idea 73's and 65's keying code, the three host states), read, not re-run
    export    per network, mesh and seed: the table, written by export_idea56 (column) or export_masks (mask) from the host runs
    tables    per network, mesh and seed: the table read back, checked, copied in canonical form
    keys      per table: idea 73's key of every view (cell x band)
    fill      per table: the bucket answers from TRAINING views, empty buckets filled (nearest same band, else constant)
    guard     a degenerate table is reported (its constant arm is the table), never a FAIL
    measure   held-out views: counted cost (column); for masks the timed ratio from the host tool (viewmask / learned arm)
    timing    the lookup tool (cpp/, nosp_x132_bucket_lookup) against the every-frame network, and its A/A twin
    summary   worst seed per mesh, worst mesh per network, GateSpec decision, unearned marks, failure breakdown, memory

Nothing here runs without the host outputs and the host tools being built; each missing input ends the run INCOMPLETE with
the reason. Quick runs use one table and are never a verdict.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import functools
import importlib.util
import json
import math
import re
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

import bucket_answer_core as Q  # noqa: E402  (this idea's tables, keys, fill, scoring, bootstrap, reductions)
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "bucket_answer.json").read_text(encoding="utf-8"))
GATE = CFG["gate"]
CRIT = CFG["criteria"]
CRITERIA_FOR_BREAKDOWN = {"ratio_vs_network": ("<=", float(CRIT["ratio_vs_network_max"])),
                          "ci_upper": ("<=", float(CRIT["ci_upper_max"])),
                          "decision_fraction": ("<=", float(CRIT["decision_fraction_max"]))}
GATE_SPEC = GateSpec(
    quantifier="every",
    unit="network",
    criteria=(Criterion("ratio_vs_network", "<=", CRITERIA_FOR_BREAKDOWN["ratio_vs_network"][1]),
              Criterion("ci_upper", "<=", CRITERIA_FOR_BREAKDOWN["ci_upper"][1]),
              Criterion("decision_fraction", "<=", CRITERIA_FOR_BREAKDOWN["decision_fraction"][1])),
    quantifier_phrase=CFG["quantifier_phrase"],
    baseline="the every-frame network's own answer on the same held-out views",
    model_scored=True,  # the answers are the host networks' recorded predictions
    notes="PROPOSED [ambigious] [need revision]; the timed criteria are INCOMPLETE until the timing stage exists.",
)
FIELDS = ["ratio_vs_network", "ci_upper", "ratio_vs_constant", "holes_per_view_bucket", "holes_per_view_network",
          "holes_per_view_constant", "fidelity", "nonconstant_bucket_share", "table_bytes"]
UNIT_RE = re.compile(r"^(?P<mesh>.+)__seed(?P<seed>\d+)$")


def _load_by_path(name: str, rel: str) -> Any:
    """A file of another idea under a private name (idea 126's pattern). Nothing of theirs is edited."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {rel}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # before exec: dataclasses look their module up by name
    spec.loader.exec_module(module)
    return module


Z = _load_by_path("idea95_size_core", CFG["tiers_core"])  # idea 95's size_core: group_names (the 9 merged meshes of idea 96)


def _meshes(spec: Dict[str, Any]) -> List[str]:
    if spec["mesh_source"] == "names":
        return [str(m) for m in spec["mesh_names"]]
    if spec["mesh_source"] == "idea95_group_names":
        return list(Z.group_names(quick=False))
    raise ValueError(f"unknown mesh_source {spec['mesh_source']!r}")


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


def _require(rel_paths: List[str], what: str) -> None:
    """A missing host output or tool ends the run INCOMPLETE with the reason (never a crash, never a guess)."""
    missing = [r for r in rel_paths if not (fc.REPO / r).exists()]
    if missing:
        raise Incomplete(f"{what}: missing {missing}; the host output or tool is not there yet")


def guarded(fn: Any) -> Any:
    """A stage body: bad input files and shapes end the run as ERROR (StepFailed) with the reason, not as a crash."""
    @functools.wraps(fn)
    def inner(ctx: Context):
        try:
            return fn(ctx)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise fc.StepFailed(f"{type(exc).__name__}: {exc}") from exc
    return inner


def _load_table(ctx: Context, unit: str) -> Dict[str, Any]:
    return Q.read_table(ctx.root / ctx.out["units"][unit]["table"])


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check()
        problem = Q.keys_module().cell_source_problem()
        if problem:
            raise Incomplete(f"idea 73's cell indexing is not pinned: {problem}")
        print(f"  pins checked: {len(CFG['pins'])} files (idea 73's and 65's keying, three host states)")
        return {"pins": sorted(CFG["pins"])}
    return Stage("source", guarded(fn), "the pins, read, not re-run: idea 73's and 65's keying, host states")


def export_stage() -> Stage:
    """Writes every table from the host outputs. Idea 56: export_idea56 (dataset, state, ONNX per seed). Ideas 100 and 106:
    export_masks (the host states, ONNX walk and MLP per seed)."""
    def fn(ctx: Context):
        import export_idea56 as E56  # the modules load the host code by path inside their functions
        import export_masks as EM
        exports: Dict[str, str] = {}
        for net, spec in ctx.p["cost_tables"].items():
            folder = ctx.stage_dir / net
            folder.mkdir(parents=True, exist_ok=True)
            seeds = [int(s) for s in spec["seeds"]]
            meshes = _meshes(spec)
            if net == "idea56":
                c = CFG["cfg56"]
                _require([c["dataset"], c["state"], c["norm_stats"]] + [c["models"].replace("<S>", str(s)) for s in seeds],
                         "idea 56 export")
                for mesh in meshes:
                    E56.export_idea56(c, folder, mesh, seeds)
            else:
                c = CFG["cfg_masks"]
                state = c["idea100_state"] if net == "idea100" else c["idea106_state"]
                _require([state, c["idea95_state"]] + ([c["idea100_source96_state"]] if net == "idea100" else []),
                         f"{net} export")
                for mesh in meshes:
                    for seed in seeds:
                        if net == "idea100":
                            EM.export_idea100(c, folder, mesh, seed)
                        else:
                            EM.export_idea106(c, folder, mesh, seed)
            exports[net] = _rel(ctx, folder)
        return {"exports": exports}
    return Stage("export", guarded(fn), "per network, mesh and seed: the table written from the host outputs (no run here)")


def tables_stage() -> Stage:
    """Per network: every table of its meshes and seeds (<mesh>__seed<S>.npz) read back from the export, checked, copied."""
    def fn(ctx: Context):
        units: Dict[str, Any] = {}
        for net, spec in ctx.p["cost_tables"].items():
            folder = ctx.root / ctx.out["exports"][net]
            seeds = {int(s) for s in spec["seeds"]}
            want = set(_meshes(spec))
            found: Dict[str, Dict[int, Any]] = {}
            for path in sorted(folder.glob("*__seed*.npz")):
                m = UNIT_RE.match(path.stem)
                if m and int(m.group("seed")) in seeds:
                    found.setdefault(m.group("mesh"), {})[int(m.group("seed"))] = path
            complete = {mesh for mesh, by_seed in found.items() if set(by_seed) == seeds}
            if complete != want:
                raise Incomplete(f"{net}: {len(complete & want)} of {len(want)} meshes have every seed {sorted(seeds)} in "
                                 f"{ctx.out['exports'][net]}")
            for mesh in sorted(want):
                for seed in sorted(seeds):
                    path = found[mesh][seed]
                    table = Q.read_table(path)
                    if Q.table_kind(table) != spec["kind"]:
                        raise ValueError(f"{path.name}: kind {Q.table_kind(table)}, configured {spec['kind']}")
                    unit = f"{net}/{mesh}/seed{seed}"
                    out = ctx.stage_dir / f"{net}__{mesh}__seed{seed}.npz"
                    np.savez(out, **table)
                    units[unit] = {"table": _rel(ctx, out), "kind": Q.table_kind(table),
                                   "source_sha256": fc.sha256_file(path), "views": int(table["view"].shape[0]),
                                   "train_views": int(np.count_nonzero(table["split"] == "train")),
                                   "heldout_views": int(np.count_nonzero(table["split"] == "heldout")),
                                   "answer_bytes_each": Q.answer_bytes(table)}
        print(f"  {len(units)} table(s) read and checked")
        return {"units": units, "order": sorted(units)}
    return Stage("tables", guarded(fn), "per network, mesh and seed: the table, checked (train and held-out views both present)")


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
            out[unit] = {"keys": _rel(ctx, path), "buckets": count,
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
            folder = ctx.stage_dir / unit.replace("/", "__")
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "bucket_answers.npz"
            if Q.table_kind(table) == "column":
                raw = Q.fill_columns(keys, table["split"], table["network_answer"], table["costs"], count)
                const = Q.constant_column(table["split"], table["costs"])
                answers, source = Q.fill_columns_full(raw, const, ctx.p["key_mode"])
                np.savez(path, answers=answers, source=source, constant=np.int64(const))
                distinct = int(np.unique(answers).size)
            else:
                raw, filled = Q.fill_masks(keys, table["split"], table["keep"], count)
                const = Q.constant_mask(table["split"], table["keep"])
                answers, source = Q.fill_masks_full(raw, filled, const, ctx.p["key_mode"])
                np.savez(path, answers=answers, source=source, constant=const)
                distinct = int(np.unique(answers, axis=0).shape[0])
            out[unit] = {"answers": _rel(ctx, path),
                         "filled_from_training": int(np.count_nonzero(source == 0)),
                         "filled_nearest": int(np.count_nonzero(source == 1)),
                         "filled_constant": int(np.count_nonzero(source == 2)),
                         "distinct_answers": distinct}
        return {"fill": out}
    return Stage("fill", guarded(fn), "per bucket: the answer from its TRAINING views only (column: lowest mean cost; mask: any view keeps)")


def guard_stage() -> Stage:
    """A degenerate table (one answer in every bucket) is reported: it is the single global answer, not a FAIL."""
    def fn(ctx: Context):
        report: Dict[str, bool] = {}
        for unit in ctx.out["order"]:
            data = np.load(ctx.root / ctx.out["fill"][unit]["answers"])
            report[unit] = Q.degenerate(data["answers"])
        path = ctx.stage_dir / "guard_report.json"
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return {"guard_report": _rel(ctx, path), "degenerate_units": sorted(u for u, flag in report.items() if flag)}
    return Stage("guard", guarded(fn), "a degenerate table is reported (the constant arm is the table), not a FAIL")


def _mask_timed_views(unit: str, table: Dict[str, Any], keys: np.ndarray, answers: np.ndarray, folder: Path) -> tuple:
    """Per held-out view (bucket median_ns, every-frame network median_ns) of a mask unit, from the host tool: idea 100's
    viewmask arm (draw step) or idea 106's learned arm (time mode). The bucket's keep rows of the held-out views go to the
    host's file format first. (2026-11-16: per-view arrays, so the ratio and its direction bootstrap are taken in measure.)"""
    import export_masks as EM
    net, mesh, seed_txt = unit.split("/")
    seed = int(seed_txt.replace("seed", ""))
    c = CFG["cfg_masks"]
    tool_key = "idea100_tool" if net == "idea100" else "idea106_tool"
    _require([c[tool_key]], f"{unit}: host tool")
    h = np.flatnonzero(table["split"] == "heldout")
    keep_ho = answers[keys[h]]
    folder.mkdir(parents=True, exist_ok=True)
    if net == "idea100":
        path = EM.bucket_viewmask_file(keep_ho, folder / "bucket_viewmask.bin")
        return EM.timed_views_100(c, mesh, seed, path, folder / "timed")
    path = EM.bucket_probs_file(keep_ho, folder / "bucket_probs.bin")
    return EM.timed_views_106(c, mesh, seed, path, 0.5, folder / "timed")


def measure_stage() -> Stage:
    """Held-out views only. Column: the counted cost and the bootstrap over whole held-out directions. Mask: holes (counted),
    and the timed ratio from the host tool with its bootstrap CI over whole held-out directions (the same bootstrap as the
    column rows; added 2026-11-16, so a mask unit's ci_upper is measured, not missing)."""
    def fn(ctx: Context):
        measured: Dict[str, Any] = {}
        for unit in ctx.out["order"]:
            table = _load_table(ctx, unit)
            keys = np.load(ctx.root / ctx.out["keys"][unit]["keys"])["keys"]
            data = np.load(ctx.root / ctx.out["fill"][unit]["answers"])
            resamples, seed = int(ctx.p["bootstrap_resamples"]), int(ctx.p["bootstrap_seed"])
            m = Q.measure_table(table, keys, data["answers"], data["constant"], resamples, seed)
            m["degenerate"] = bool(Q.degenerate(data["answers"]))
            if Q.table_kind(table) == "mask":
                folder = ctx.stage_dir / unit.replace("/", "__") / "host_tool"
                bucket_ns, net_ns = _mask_timed_views(unit, table, keys, data["answers"], folder)
                bucket_ns = np.asarray(bucket_ns, np.float64)
                net_ns = np.asarray(net_ns, np.float64)
                h = np.flatnonzero(table["split"] == "heldout")
                point, lo, hi = Q.split_bootstrap_ci(bucket_ns, net_ns, table["direction_id"][h], resamples, seed)
                m.update({"ratio_vs_network": point, "ci_lower": lo, "ci_upper": hi})
                np.savez(folder / "timed_views.npz", bucket_ns=bucket_ns, net_ns=net_ns, direction_id=table["direction_id"][h])
            measured[unit] = m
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
    return Stage("measure", guarded(fn), "held-out views: counted cost (column) or holes plus the host tool's timed ratio and CI (mask)")


def timing_stage() -> Stage:
    """Per unit: the lookup tool times the bucket arm against the every-frame network (and its A/A twin) on the held-out
    views. Column units: the table arm (a column answer). Mask units (2026-11-16): the masktable arm (a row number, with the
    bucket's keep rows in --mask-rows). The inputs (the every-frame network's features and ONNX file) come from the export
    stage's timing json; a unit without them is INCOMPLETE with the reason."""
    def fn(ctx: Context):
        t = CFG["timing"]
        tool = fc.REPO / t["tool"]
        if not tool.is_file():
            raise Incomplete(f"the lookup tool {t['tool']} is not built (build it with cpp/build_tool.bat)")
        decision: Dict[str, float] = {}
        aa: Dict[str, float] = {}
        count = Q.n_keys(ctx.p["key_mode"])
        for unit in ctx.out["order"]:
            table = _load_table(ctx, unit)
            kind = Q.table_kind(table)
            net, mesh, seed_txt = unit.split("/")
            meta_path = ctx.root / ctx.out["exports"][net] / Q.timing_meta_name(mesh, int(seed_txt.replace("seed", "")))
            if not meta_path.is_file():
                raise Incomplete(f"{unit}: timing inputs not exported ({meta_path.name}: the every-frame network's features "
                                 f"and ONNX file for the held-out views); the export stage did not write them")
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta["kind"] != kind:
                raise fc.StepFailed(f"{unit}: timing inputs are {meta['kind']}, the table is {kind}")
            onnx = Path(meta["onnx"])
            onnx = onnx if onnx.is_absolute() else meta_path.parent / onnx
            features = meta_path.parent / meta["features"]
            if not onnx.is_file() or not features.is_file():
                raise Incomplete(f"{unit}: timing inputs name a missing file ({onnx} or {features})")
            fill = np.load(ctx.root / ctx.out["fill"][unit]["answers"])
            folder = ctx.stage_dir / unit.replace("/", "__") / "timing"
            folder.mkdir(parents=True, exist_ok=True)
            keys_file = folder / "keys_table.bin"
            mask_rows = mask_width = None
            if kind == "column":
                Q.write_key_table(keys_file, Q.column_entries(fill["answers"], int(fill["constant"])), count)
            else:
                rows, entries = Q.mask_rows_for_tool(fill["answers"], fill["constant"])
                Q.write_key_table(keys_file, entries, count)
                mask_rows = folder / "mask_rows.bin"
                rows.tofile(mask_rows)
                mask_width = int(rows.shape[1])
            h = np.flatnonzero(table["split"] == "heldout")
            poses = folder / "poses.f64"
            np.ascontiguousarray(np.column_stack([table["direction"][h], table["shell"][h]]), np.float64).tofile(poses)
            prefix = folder / "lookup"
            cmd = Q.timing_command(tool, meta=meta, onnx=onnx, features=features, keys_file=keys_file, poses=poses,
                                   prefix=prefix, timing=t, kind=kind, mask_rows=mask_rows, mask_width=mask_width)
            fc.run(cmd, log=folder / "timing.log")
            with open(str(prefix) + "_summary.csv", newline="", encoding="utf-8") as f:
                med = {row["arm"]: float(row["median_ns"]) for row in csv.DictReader(f)}
            decision[unit] = med["bucket"] / med["net"]
            aa[unit] = med["net_b"] / med["net"]
        return {"decision_fraction": decision, "aa": aa}
    return Stage("timing", guarded(fn), "per unit: the lookup tool's bucket arm vs the every-frame network, and its A/A twin")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        measured = json.loads((ctx.root / ctx.out["measure"]).read_text(encoding="utf-8"))
        timed = ctx.out.get("decision_fraction", {})
        per: Dict[str, Dict[str, float]] = {}
        for unit, m in measured.items():
            row = {f: float(m[f]) for f in FIELDS}
            row["decision_fraction"] = float(timed.get(unit, float("nan")))
            per[unit] = row
        red = Q.reduce_units(per, [*FIELDS, "decision_fraction"])

        # Timed gaps first: a unit without its timed metric is INCOMPLETE, never a FAIL built on missing numbers.
        gaps = []
        for net, r in red.items():
            if not math.isfinite(r["ratio_vs_network"]):
                gaps.append(f"{net}: timed ratio not measured")
            if not math.isfinite(r["ci_upper"]):
                gaps.append(f"{net}: CI of the timed ratio not computed")
            if not math.isfinite(r["decision_fraction"]):
                gaps.append(f"{net}: decision_fraction not measured (timing stage)")
        aa = ctx.out.get("aa")
        if aa is None:
            gaps.append("A/A control not measured (timing stage)")
        else:
            for unit, ratio in aa.items():
                if not abs(float(ratio) - 1.0) <= float(CFG["timing"]["aa_ratio_max"]):
                    gaps.append(f"{unit}: A/A ratio {float(ratio):.5f} outside 1 +- {CFG['timing']['aa_ratio_max']}")
        if gaps:
            raise Incomplete("timed metrics missing or out of limits: " + "; ".join(gaps))

        rows = [Q.gate_row(net, r) for net, r in red.items()]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        unearned: Dict[str, str] = {}
        for row in rows:
            reason = Q.unearned_reason(GATE_SPEC.unit_passes(row), red[row["unit"]]["ratio_vs_constant"])
            if reason:
                unearned[row["unit"]] = reason
        note = "" if not unearned else "; UNEARNED (verdict kept): " + "; ".join(f"{k}: {v}" for k, v in unearned.items())

        def f(v: Any) -> str:
            return f"{v:.4f}" if isinstance(v, (int, float)) and math.isfinite(v) else "n/a"

        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "",
                 f"Gate status: {CFG['gate_status']}. Decision: {result.verdict}, {result.passed}/{result.total} networks pass "
                 f"({result.detail}{note}).", "", CFG["gate_note"], "",
                 "## Gate: bucket / every-frame network, worst seed then worst mesh", "",
                 "| network | meshes | seeds | bucket / network | CI upper | decision fraction | gate |",
                 "|---|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            r = red[row["unit"]]
            word = "pass" if GATE_SPEC.unit_passes(row) else "fail"
            if row["unit"] in unearned:
                word = "pass (unearned)"
            lines.append(f"| {row['unit']} | {int(r['meshes'])} | {int(r['seeds_min'])} | {f(row['ratio_vs_network'])} | "
                         f"{f(row['ci_upper'])} | {f(row['decision_fraction'])} | {word} |")
        lines += ["", "## Failure breakdown", ""]
        for row in rows:
            miss = Q.failing_criteria(row, CRITERIA_FOR_BREAKDOWN)
            lines.append(f"- {row['unit']}: " + ("; ".join(miss) if miss else "no failing criterion"))
        lines += ["", "## Reported, never gated", "",
                  "| network | bucket / constant (single global answer) | holes per view: bucket, network, constant | "
                  "fidelity | non-constant buckets | table bytes |",
                  "|---|---:|---:|---:|---:|---:|"]
        for net, r in red.items():
            lines.append(f"| {net} | {f(r['ratio_vs_constant'])} | {f(r['holes_per_view_bucket'])}, "
                         f"{f(r['holes_per_view_network'])}, {f(r['holes_per_view_constant'])} | {f(r['fidelity'])} | "
                         f"{f(r['nonconstant_bucket_share'])} | {int(r['table_bytes'])} |")
        lines += ["", "## Per table (reported)", "", "| unit | kind | degenerate | held-out directions | ratio CI upper |",
                  "|---|---|---|---:|---:|"]
        for unit, m in measured.items():
            lines.append(f"| {unit} | {m['kind']} | {m['degenerate']} | {m['heldout_directions']} | {f(m['ci_upper'])} |")
        lines += ["", "## A/A control and memory", "",
                  "- A/A control (every_b / every, per unit): " + ("; ".join(f"{u}: {float(v):.5f}" for u, v in aa.items())
                                                                  if aa else "not measured") + ".",
                  f"- Table memory: {sum(int(m['table_bytes']) for m in measured.values())} bytes over {len(measured)} tables "
                  "(column: 4 bytes per bucket; mask: G bits per bucket; the keying is not counted).", "",
                  "## What this does not say", "",
                  "- The gate is PROPOSED and [ambigious] [need revision]; the owner confirms it before any run.",
                  "- Ideas 100 and 106: the timed ratio and its CI come from the host tool's per-view medians on the held-out views, "
                  "resampled over whole directions (the same bootstrap as the column rows).",
                  "- A bucket answer chosen by mean cost (or any-view-keeps) can be wrong for single views inside the bucket.",
                  "- The held-out views are unseen directions (y > 0.7), so they are served by the nearest-bucket fill.",
                  "- Quick runs use one table and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per network)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256=_digests(), key_mode=CFG["key_mode"],
                bootstrap_resamples=int(CFG["bootstrap_resamples"]), bootstrap_seed=int(CFG["bootstrap_seed"])),
    full=dict(cost_tables=CFG["cost_tables"], expected_units=len(CFG["cost_tables"])),
    quick=dict(cost_tables=CFG["quick_cost_tables"], expected_units=len(CFG["quick_cost_tables"])),
)

STAGES = [source_stage(), export_stage(), tables_stage(), keys_stage(), fill_stage(), guard_stage(), measure_stage(),
          timing_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
