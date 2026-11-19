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
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import bucket_answer_core as Q  # noqa: E402  (this idea's tables, keys, fill, scoring, bootstrap, reductions)
import serve_core as SC  # noqa: E402  (the per-frame path: served rule, calibration, tool files; rework 2026-11-16)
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
                    np.savez_compressed(out, **table)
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
                # Rework 2026-11-16: idea 100 tables carry warm-up samples (the network's build-time answers inside every
                # cell at the host's distances); they fill the buckets with the training views (any-view-keeps).
                warm_keys = None
                if "warm_keep" in table:
                    warm_keys = Q.view_keys({"direction": table["warm_direction"], "shell": table["warm_shell"]},
                                            ctx.p["key_mode"])
                raw, filled = Q.fill_masks(keys, table["split"], table["keep"], count, warm_keys,
                                           table.get("warm_keep"))
                const = Q.constant_mask(table["split"], table["keep"])
                answers, source = Q.fill_masks_full(raw, filled, const, ctx.p["key_mode"])
                extra = {} if warm_keys is None else {"warm_keys": warm_keys}
                np.savez(path, answers=answers, source=source, constant=const, **extra)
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


def _unit_parts(unit: str) -> tuple:
    net, mesh, seed_txt = unit.split("/")
    return net, mesh, int(seed_txt.replace("seed", ""))


def _mask_timed_views(unit: str, table: Dict[str, Any], keys: np.ndarray, answers: np.ndarray, folder: Path,
                      served_keep: Any = None) -> Dict[str, Any]:
    """Per held-out view draw (idea 100: viewmask arm) or build (idea 106: learned arm) median_ns of the bucket arm and of
    the every-frame network, from the host tool: {"bucket", "net"} and, for idea 100, "backface" and the bucket arm's
    upload. The bucket's rows of the held-out views go to the host's file format first. Rework 2026-11-16: an idea 100
    unit draws the SERVED masks (the per-frame path's answer on every frame: table, cache, miss or fallback)."""
    import export_masks as EM
    net, mesh, seed = _unit_parts(unit)
    c = CFG["cfg_masks"]
    tool_key = "idea100_tool" if net == "idea100" else "idea106_tool"
    _require([c[tool_key]], f"{unit}: host tool")
    h = np.flatnonzero(table["split"] == "heldout")
    keep_ho = answers[keys[h]] if served_keep is None else np.asarray(served_keep, np.uint8)
    folder.mkdir(parents=True, exist_ok=True)
    if net == "idea100":
        path = EM.bucket_viewmask_file(keep_ho, folder / "bucket_viewmask.bin")
        return EM.timed_views_100(c, mesh, seed, path, folder / "timed")
    path = EM.bucket_probs_file(keep_ho, folder / "bucket_probs.bin")
    bucket_ns, net_ns = EM.timed_views_106(c, mesh, seed, path, 0.5, folder / "timed")
    return {"bucket": bucket_ns, "net": net_ns}


def timing_stage() -> Stage:
    """Per unit, on the held-out views, with the lookup tool (cpp/, native ONNX Runtime; rework 2026-11-16):
      1. thread sweep: the every-frame network at 1, 4 and 8 intra-op threads (and INT8 when its held-out check passed);
         the fastest median is picked and logged (sweep_summary.csv, timing.json);
      2. idea 100 units (native features + walk): the miss cost = the picked arm's features + infer + walk + pack phase
         medians + the host's measured upload of one mask; each bucket's state (sure / unsure) from its slack on the
         warm-up and far training samples (serve_core.bucket_states); the per-frame path is the served arm;
      3. the gated run: net (picked spec), net_b (its A/A twin), bucket (served for idea 100, else the pure table), and for
         idea 100 the pure table as `table`. decision_fraction = bucket / net, the A/A = net_b / net. For idea 100 the
         tool's per-frame paths must equal the Python rule's (serve_core.serve_policy); the served masks are saved for
         the measure stage's host draw.
    A unit without its timing json is INCOMPLETE with the reason."""
    def fn(ctx: Context):
        import export_masks as EM
        t = CFG["timing"]
        sv = CFG["serve"]
        tool = fc.REPO / t["tool"]
        if not tool.is_file():
            raise Incomplete(f"the lookup tool {t['tool']} is not built (build it with cpp/build_tool.bat)")
        decision: Dict[str, float] = {}
        aa: Dict[str, float] = {}
        detail: Dict[str, Any] = {}
        count = Q.n_keys(ctx.p["key_mode"])
        for unit in ctx.out["order"]:
            table = _load_table(ctx, unit)
            kind = Q.table_kind(table)
            net, mesh, seed = _unit_parts(unit)
            meta_path = ctx.root / ctx.out["exports"][net] / Q.timing_meta_name(mesh, seed)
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
            native = None
            if meta.get("tree") and meta.get("cameras"):
                native = {"cameras": meta_path.parent / meta["cameras"], "rig": meta["rig"],
                          "unit_radius": meta["unit_radius"], "tree": meta_path.parent / meta["tree"], "tau": meta["tau"]}
            onnx_q = meta.get("onnx_q") if native else None
            fill = np.load(ctx.root / ctx.out["fill"][unit]["answers"])
            keys = np.load(ctx.root / ctx.out["keys"][unit]["keys"])["keys"]
            folder = ctx.stage_dir / unit.replace("/", "__") / "timing"
            folder.mkdir(parents=True, exist_ok=True)
            h = np.flatnonzero(table["split"] == "heldout")
            poses = folder / "poses.f64"
            np.ascontiguousarray(np.column_stack([table["direction"][h], table["shell"][h]]), np.float64).tofile(poses)

            # 1. the thread (and INT8) sweep of the every-frame network, logged
            sweep_arms = SC.network_arms([int(x) for x in t["threads"]], onnx_q is not None)
            cmd = Q.timing_command(tool, meta=meta, onnx=onnx, features=features, keys_file=None, poses=poses,
                                   prefix=folder / "sweep", timing=t, kind=kind, arms=sweep_arms, onnx_q=onnx_q,
                                   native=native)
            fc.run(cmd, log=folder / "sweep.log")
            pick = SC.pick_network(SC.read_summary(str(folder / "sweep") + "_summary.csv"), sweep_arms)
            sweep_phases = SC.read_phases(str(folder / "sweep") + "_phases.csv")
            print(f"  {unit}: network sweep {pick['all']} -> {pick['arm']} ({pick['threads']} threads, {pick['quant']})")

            # 2. the tables, and for idea 100 the served rule's states
            keys_file = folder / "keys_table.bin"
            mask_rows = mask_width = None
            rows = entries = states = None
            if kind == "column":
                Q.write_key_table(keys_file, Q.column_entries(fill["answers"], int(fill["constant"])), count)
            else:
                rows, entries = Q.mask_rows_for_tool(fill["answers"], fill["constant"])
                Q.write_key_table(keys_file, entries, count)
                mask_rows = folder / "mask_rows.bin"
                rows.tofile(mask_rows)
                mask_width = int(rows.shape[1])
            served = None
            serve_info: Dict[str, Any] = {}
            if kind == "mask" and native is not None:
                if "warm_keys" not in fill.files or "group_triangles" not in table:
                    raise fc.StepFailed(f"{unit}: an idea 100 table needs its warm-up samples and group triangles")
                facts = EM.host_draw_facts(CFG["cfg_masks"], mesh)
                miss = SC.miss_cost_ns(sweep_phases[pick["arm"]], facts["upload_ns_per_entry"])
                tr = np.flatnonzero(table["split"] == "train")
                sample_keys = np.concatenate([fill["warm_keys"], keys[tr]])
                sample_keep = np.vstack([table["warm_keep"], table["keep"][tr]])
                slack, samples = SC.bucket_slack(fill["answers"], sample_keys, sample_keep, table["group_triangles"])
                states = SC.bucket_states(slack, facts["ns_per_triangle"], miss, float(sv["reuse_frames"]))
                state_file = SC.write_int32_entries(folder / "state.bin", SC.state_entries(states), count)
                served = {"state": state_file, "fine_per_side": int(sv["fine_per_side"]), "miss_cost_ns": miss,
                          "budget_ns": float(sv["miss_budget_ns"]), "cache_rows": int(sv["cache_rows"])}
                serve_info = {"miss_cost_ns": miss, "facts": facts, "unsure_buckets": int(np.count_nonzero(states)),
                              "slack_threshold_triangles": SC.slack_threshold(facts["ns_per_triangle"], miss,
                                                                              float(sv["reuse_frames"])),
                              "buckets_without_samples": int(np.count_nonzero(samples == 0)),
                              "miss_net_phases": sweep_phases[pick["arm"]]}

            # 3. the gated run
            prefix = folder / "lookup"
            cmd = Q.timing_command(tool, meta=meta, onnx=onnx, features=features, keys_file=keys_file, poses=poses,
                                   prefix=prefix, timing=t, kind=kind, mask_rows=mask_rows, mask_width=mask_width,
                                   net_spec=pick["spec"], onnx_q=onnx_q if pick["quant"] == "int8" else None,
                                   native=native, served=served)
            fc.run(cmd, log=folder / "timing.log")
            summ = SC.read_summary(str(prefix) + "_summary.csv")
            phases = SC.read_phases(str(prefix) + "_phases.csv")
            decision[unit] = summ["bucket"]["median_ns"] / summ["net"]["median_ns"]
            aa[unit] = summ["net_b"]["median_ns"] / summ["net"]["median_ns"]
            d: Dict[str, Any] = {"pick": pick, "net_ns": summ["net"]["median_ns"], "bucket_ns": summ["bucket"]["median_ns"],
                                 "phases": phases, "served": served is not None, **serve_info}
            if served is not None:
                tool_paths = SC.read_paths(str(prefix) + "_paths.csv").get("bucket")
                fine = SC.fine_keys(table["direction"][h], table["shell"][h], int(sv["fine_per_side"]))
                miss_masks = table["keep"][h]
                if pick["quant"] == "int8":
                    miss_masks = np.load(meta_path.parent / meta["keep_q"])
                served_keep, paths = SC.serve_policy(keys[h], fine, entries, SC.state_entries(states), rows, miss_masks,
                                                     served["miss_cost_ns"], served["budget_ns"], served["cache_rows"])
                if tool_paths != paths:
                    raise fc.StepFailed(f"{unit}: the tool's per-frame paths differ from serve_policy's")
                served_path = folder / "served.npz"
                np.savez(served_path, served_keep=served_keep, paths=np.asarray(paths))
                d.update({"served_masks": _rel(ctx, served_path), "shares": SC.path_shares(paths),
                          "hit_ns": summ["table"]["median_ns"]})
            else:
                d.update({"shares": {"table": 1.0, "cache": 0.0, "miss": 0.0, "fallback": 0.0},
                          "hit_ns": summ["bucket"]["median_ns"]})
            detail[unit] = d
        path = ctx.stage_dir / "timing.json"
        path.write_text(json.dumps(detail, indent=2, default=float), encoding="utf-8")
        return {"decision_fraction": decision, "aa": aa, "timing_detail": _rel(ctx, path)}
    return Stage("timing", guarded(fn), "per unit: the network thread / INT8 sweep, the served rule's states, then the lookup "
                                        "tool's bucket arm vs the every-frame network and its A/A twin")


def counted_rows(timed: Mapping[str, Any], paths: Sequence[str], hit_ns: float, miss_cost: float, net_ns: float,
                 shares: Mapping[str, float], direction_id: np.ndarray, resamples: int, seed: int) -> Dict[str, Any]:
    """Reported beside the gate (idea 100 units): lookup + miss inference + draw per frame against back-face, the
    every-frame network's features + inference + walk + draw against back-face, the bucket draw alone against back-face
    (each with its whole-direction bootstrap CI), and the path shares. Pure (a test checks it on synthetic arrays)."""
    decision = SC.decision_ns_per_view(paths, hit_ns, miss_cost)
    draw = np.asarray(timed["bucket"], np.float64)
    bucket = decision + draw
    netc = float(net_ns) + np.asarray(timed["net"], np.float64)
    base = np.asarray(timed["backface"], np.float64)
    out: Dict[str, Any] = {}
    for name, num in (("counted_bucket_vs_backface", bucket), ("counted_network_vs_backface", netc),
                      ("draw_bucket_vs_backface", draw)):
        point, lo, hi = Q.split_bootstrap_ci(num, base, direction_id, resamples, seed)
        out.update({name: point, f"{name}_ci_lower": lo, f"{name}_ci_upper": hi})
    out.update({"decision_ns_per_frame": float(decision.mean()), "draw_bucket_ns_per_frame": float(draw.mean()),
                "backface_ns_per_frame": float(base.mean()), "network_decision_ns_per_frame": float(net_ns),
                "bucket_upload_ns_resident": float(timed.get("bucket_upload_ns", float("nan"))),
                "bucket_entries": int(timed.get("bucket_entries", 0))})
    out.update({f"share_{p}": float(shares[p]) for p in SC.PATHS})
    return out


def measure_stage() -> Stage:
    """Held-out views only. Column: the counted cost and the bootstrap over whole held-out directions. Mask: holes (counted),
    and the timed ratio from the host tool with its bootstrap CI over whole held-out directions. Rework 2026-11-16 (runs
    after timing): an idea 100 unit draws the served masks (the per-frame path) and reports, beside the gate, lookup + miss
    inference + draw per frame against back-face, the network's inference + draw against back-face, and the path shares."""
    def fn(ctx: Context):
        measured: Dict[str, Any] = {}
        details = json.loads((ctx.root / ctx.out["timing_detail"]).read_text(encoding="utf-8"))
        for unit in ctx.out["order"]:
            table = _load_table(ctx, unit)
            keys = np.load(ctx.root / ctx.out["keys"][unit]["keys"])["keys"]
            data = np.load(ctx.root / ctx.out["fill"][unit]["answers"])
            resamples, seed = int(ctx.p["bootstrap_resamples"]), int(ctx.p["bootstrap_seed"])
            m = Q.measure_table(table, keys, data["answers"], data["constant"], resamples, seed)
            m["degenerate"] = bool(Q.degenerate(data["answers"]))
            det = details.get(unit, {})
            if Q.table_kind(table) == "mask":
                folder = ctx.stage_dir / unit.replace("/", "__") / "host_tool"
                h = np.flatnonzero(table["split"] == "heldout")
                served_keep = None
                paths: List[str] = []
                if det.get("served"):
                    with np.load(ctx.root / det["served_masks"]) as z:
                        served_keep = np.asarray(z["served_keep"], np.uint8)
                        paths = [str(p) for p in z["paths"]]
                    vis = table["visible"][h].astype(bool)
                    m["holes_per_view_served"] = float(np.mean((vis & ~served_keep.astype(bool)).sum(axis=1)))
                timed = _mask_timed_views(unit, table, keys, data["answers"], folder, served_keep)
                bucket_ns = np.asarray(timed["bucket"], np.float64)
                net_ns = np.asarray(timed["net"], np.float64)
                point, lo, hi = Q.split_bootstrap_ci(bucket_ns, net_ns, table["direction_id"][h], resamples, seed)
                m.update({"ratio_vs_network": point, "ci_lower": lo, "ci_upper": hi})
                arrays = {k: np.asarray(v, np.float64) for k, v in timed.items() if isinstance(v, np.ndarray)}
                np.savez(folder / "timed_views.npz", direction_id=table["direction_id"][h], **arrays)
                if det.get("served"):
                    m.update(counted_rows(timed, paths, float(det["hit_ns"]), float(det["miss_cost_ns"]),
                                          float(det["net_ns"]), det["shares"], table["direction_id"][h], resamples, seed))
            measured[unit] = m
        path = ctx.stage_dir / "measure.json"
        path.write_text(json.dumps(measured, indent=2), encoding="utf-8")
        csv_path = ctx.stage_dir / "measure.csv"
        cols: List[str] = ["unit"]
        for m in measured.values():
            cols += [k for k in m if k not in cols]
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for unit, m in measured.items():
                w.writerow({"unit": unit, **m})
        return {"measure": _rel(ctx, path), "measure_csv": _rel(ctx, csv_path), "units": sorted(measured)}
    return Stage("measure", guarded(fn), "held-out views: counted cost (column) or holes plus the host tool's timed ratio and "
                                         "CI (mask); idea 100: the served masks and the counted line vs back-face")


def counted_lines(measured: Mapping[str, Mapping[str, Any]], details: Mapping[str, Mapping[str, Any]]) -> List[str]:
    """The summary's counted section (reported beside the gate, never gated; rework 2026-11-16): per unit the picked
    network (threads, fp32 / INT8), its per-frame decision time, the lookup, the miss cost, the path shares, and
    lookup + miss inference + draw per frame / back-face against the network's inference + draw / back-face; per tier the
    worst seed per mesh, then the median over the tier's meshes (idea 136's reading)."""
    def f(v: Any) -> str:
        return f"{float(v):.4f}" if isinstance(v, (int, float)) and math.isfinite(float(v)) else "n/a"

    def ns(v: Any) -> str:
        return f"{float(v):.0f}" if isinstance(v, (int, float)) and math.isfinite(float(v)) else "n/a"

    out = ["", "## Per frame, counted (reported beside the gate, never gated)", "",
           "Bucket = lookup + miss inference + draw per frame; network = features + inference + walk + draw per frame; both "
           "over exact back-face culling's draw on the same held-out views (95 % CI over whole directions).", "",
           "| unit | network pick | network ns / frame | lookup ns / frame | miss cost ns | table / cache / miss / fallback | "
           "bucket counted / back-face (CI upper) | network counted / back-face (CI upper) |",
           "|---|---|---:|---:|---:|---|---:|---:|"]
    counted: Dict[str, Dict[str, float]] = {}
    for unit, d in details.items():
        m = measured.get(unit, {})
        pick = d.get("pick", {})
        sh = d.get("shares", {})
        out.append(f"| {unit} | {pick.get('arm', 'n/a')} ({pick.get('threads', '?')} threads, {pick.get('quant', '?')}) | "
                   f"{ns(d.get('net_ns'))} | {ns(d.get('hit_ns'))} | {ns(d.get('miss_cost_ns', float('nan')))} | "
                   f"{f(sh.get('table'))} / {f(sh.get('cache'))} / {f(sh.get('miss'))} / {f(sh.get('fallback'))} | "
                   f"{f(m.get('counted_bucket_vs_backface'))} ({f(m.get('counted_bucket_vs_backface_ci_upper'))}) | "
                   f"{f(m.get('counted_network_vs_backface'))} ({f(m.get('counted_network_vs_backface_ci_upper'))}) |")
        if "counted_bucket_vs_backface" in m:
            counted[unit] = {k: float(m[k]) for k in ("counted_bucket_vs_backface", "counted_network_vs_backface",
                                                      "draw_bucket_vs_backface")}
    if counted:
        tiers = {k: SC.reduce_tiers(counted, k) for k in ("counted_bucket_vs_backface", "counted_network_vs_backface",
                                                          "draw_bucket_vs_backface")}
        out += ["", "Per tier (worst seed per mesh, median over the meshes):", "",
                "| tier | bucket counted / back-face | bucket draw only / back-face | network counted / back-face |",
                "|---|---:|---:|---:|"]
        for tier in tiers["counted_bucket_vs_backface"]:
            out.append(f"| {tier} | {f(tiers['counted_bucket_vs_backface'][tier])} | "
                       f"{f(tiers['draw_bucket_vs_backface'][tier])} | {f(tiers['counted_network_vs_backface'][tier])} |")
    return out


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
        lines += counted_lines(measured, json.loads((ctx.root / ctx.out["timing_detail"]).read_text(encoding="utf-8")))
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
                  "- The held-out views are unseen directions (y > 0.7): ideas 56 and 106 serve them from the nearest-bucket fill; "
                  "idea 100's buckets there are filled by warm-up samples (the network's build-time answers inside each cell).",
                  "- Idea 100's bucket arm is the per-frame path (table, view cache, miss inference, fallback); its decision "
                  "time is the served arm's (lookup plus any miss), its draw the served masks'. The counted section is "
                  "reported only; the gate is unchanged.",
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

# Rework 2026-11-16: timing runs before measure (the served masks of idea 100 come from the timing stage's rule).
STAGES = [source_stage(), export_stage(), tables_stage(), keys_stage(), fill_stage(), guard_stage(), timing_stage(),
          measure_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
