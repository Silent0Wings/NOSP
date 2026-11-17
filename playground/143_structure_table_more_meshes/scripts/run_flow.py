"""
Idea 143 - idea 65's direction table on more meshes, sized by the training data, with the lookup timed and counted.
Plan: .ignore/implementation/plan_structure_table_more_meshes.md (owner request, 2026-11-16). CODED, NOT RUN.

Idea 65 failed 2 of 6: it wins on the bunny, ties on the two dragons, and has only 3 meshes. This flow reads idea 72's
recorded panel (9 meshes, 240 directions x 6 shells, 8 structures counted per view) and measures nothing again:

    inputs    idea 72's pose lists and per-view costs, the mesh files' sha256, the pins
    headroom  per mesh x split: the per-view ceiling against the best single structure, BEFORE any table
    score     per mesh x split: size the table from the training density, fit it, score the held-out views
    timing    the O(1) lookup, timed by idea 141's tool; the counted ratio where a time per unit is recorded
    summary   the gate, the original gate reading, no-headroom meshes, sizes, path shares, lookup time

Gate: owner proposal accepted, item 64 (owner_decisions, 2026-11-16). A unit with headroom on interleaved must reach
<= 0.97; a no-headroom unit and every cap_holdout unit must do no harm (<= 1.0). Idea 65's criterion (every unit
<= 0.97) is printed beside the verdict as the original gate reading and never decides.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: those folders hold a run_flow.py too, and this idea's own must win.
for _other in ("46_per_view_selection_regret_loss", "56_classifier_vs_sah"):
    _path = _playground / _other / "scripts"
    if str(_path) not in sys.path:
        sys.path.append(str(_path))

import flow_common as fc  # type: ignore # noqa: E402
import selector_core as C  # noqa: E402  (idea 46: pose reader and the two fold definitions)
import classifier_core as K  # noqa: E402  (idea 56: bootstrap over whole directions)
import table_sizing_core as T  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

D = T.D  # idea 141's decision_timing.py, loaded by path: the table file and the tool's contract

CONFIG = IDEA / "configs" / "table.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
SPLITS: Tuple[str, ...] = tuple(CFG["splits"])
MEMBERS: Tuple[str, ...] = tuple(CFG["members"])
DIRS = int(CFG["directions_per_shell"])
SHELL_COUNT = len(CFG["shells"].split(","))
MAX_RATIO = float(CFG["gate_max_ratio"])
SIZING = CFG["sizing"]
PROPOSAL = CFG["gate_proposal"]
UPSTREAM = fc.OUTPUT / CFG["upstream"]["idea"] / CFG["upstream"]["run"]
PANEL_SCORES = UPSTREAM / CFG["upstream"]["scores"]
PRICES = fc.OUTPUT / CFG["timing"]["prices"]["idea"] / CFG["timing"]["prices"]["verdict"]
PIN_RE = re.compile(r"^(|[0-9a-f]{64})$")

GATE = ("for every mesh (the 9 measured meshes of idea 72's panel) and every split (interleaved, cap_holdout): pooled table "
        "cost / pooled best-single-structure cost on the held-out views <= 0.97 where the unit has headroom on seen "
        "directions (interleaved, per-view ceiling on the training views <= 0.97), and <= 1.0 (do no harm) for a unit with "
        "no headroom and for every cap_holdout unit")

# Idea 65's criterion over the same units: reported as the "original gate reading", never deciding.
ORIGINAL_GATE = CFG["original_gate"]["text"]

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh x split",
    # excess_vs_limit = table / best single - the unit's own limit (0.97 with headroom on interleaved, else 1.0).
    criteria=(Criterion("excess_vs_limit", "<=", 0.0),),
    quantifier_phrase="for every mesh (the 9 measured meshes of idea 72's panel) and every split",
    min_units=len(MESHES) * len(SPLITS),
    baseline_nested=True,  # the best single structure is one of the table's own answers
    baseline="the single structure with the lowest pooled composite on the same training views, scored on the same "
             "held-out views; the default SAH and the per-view ceiling reported beside it",
    notes="gate: owner proposal accepted, item 64 (owner_decisions, 2026-11-16). Counted composite from idea 72's "
          "recorded per-view costs (not re-measured); a direction x distance-band table sized by the training-view "
          "density, thin and empty keys take the best single structure; a unit's limit is 0.97 with headroom on "
          "interleaved and 1.0 (do no harm) with no headroom or on cap_holdout; the headroom mark reads training "
          "views only; idea 65's criterion (every unit <= 0.97) is printed as the original gate reading")

DECLARED = ("gate: owner proposal accepted, item 64 (owner_decisions, 2026-11-16): headroom units on interleaved <= 0.97, "
            "no-headroom and cap_holdout units do no harm (<= 1.0); idea 65's criterion is reported as the original "
            "gate reading")


# -- helpers ----------------------------------------------------------------------------

def rel(path: Path) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


def upstream_paths(mesh: str) -> Tuple[Path, Path]:
    """(pose list, per-view costs) recorded by idea 72 for this mesh."""
    base = UPSTREAM / CFG["upstream"]["stage_dir"]
    return base / CFG["upstream"]["poses"].format(mesh=mesh), base / CFG["upstream"]["costs"].format(mesh=mesh)


def check_pin(key: str, path: Path) -> None:
    """A pin is empty (not yet filled) or 64 lowercase hex; a filled pin must match its file."""
    value = str(CFG["pins"][key])
    if not PIN_RE.match(value):
        raise fc.StepFailed(f"config pin {key!r} is not empty and not a 64-character sha256")
    if value:
        if not path.is_file():
            raise Incomplete(f"pin {key!r} is set but {rel(path)} is missing")
        digest = fc.sha256_file(path)
        if digest != value:
            raise fc.StepFailed(f"{rel(path)}: sha256 {digest}, pinned {value}")


def check_mesh(mesh: str) -> None:
    """The bunny (null) is the tools' own SHA-checked default. Any other mesh file is checked by sha256 when present;
    a missing file is reported, not fatal: this flow reads recorded costs and never opens the mesh."""
    entry = CFG["meshes"][mesh]
    if entry is None:
        return
    path = fc.REPO / entry["path"]
    if not path.is_file():
        print(f"{mesh}: mesh file {entry['path']} is absent; the recorded costs are read without it", flush=True)
        return
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")


def member_matrix(arrays: Mapping[str, np.ndarray], members: Sequence[str], views: int) -> np.ndarray:
    """(views, len(members)) raw per-view costs in member order. Refuses a missing member or a wrong length."""
    columns = []
    for name in members:
        if name not in arrays:
            raise ValueError(f"no recorded costs for {name!r}")
        column = np.asarray(arrays[name], np.float64)
        if column.shape != (views,):
            raise ValueError(f"{name!r} has shape {column.shape}, expected ({views},)")
        columns.append(column)
    return np.stack(columns, axis=1)


def load_mesh(mesh: str) -> Dict[str, Any]:
    """Idea 72's pose list and per-view costs of one mesh, paired by row index and checked."""
    poses_p, costs_p = upstream_paths(mesh)
    for label, path in (("pose list", poses_p), ("per-view costs", costs_p)):
        if not path.is_file():
            raise Incomplete(f"{mesh}: {label} missing at {rel(path)}; it is an output of idea 72's full run, and "
                             "this flow reads it without making it")
    poses = C.read_poses(poses_p)
    n = len(poses.view_ids)
    if n != SHELL_COUNT * DIRS:
        raise fc.StepFailed(f"{mesh}: {n} poses, expected {SHELL_COUNT} shells x {DIRS} directions")
    if not np.array_equal(poses.shells, np.arange(n, dtype=np.int64) // DIRS):
        raise fc.StepFailed(f"{mesh}: radii do not form {SHELL_COUNT} shells in record order")
    with np.load(costs_p) as z:
        try:
            raw = member_matrix({k: z[k] for k in z.files}, MEMBERS, n)
        except ValueError as exc:
            raise fc.StepFailed(f"{mesh}: {rel(costs_p)}: {exc}") from exc
    try:
        costs, charged = T.clean_costs(raw)
    except ValueError as exc:
        raise fc.StepFailed(f"{mesh}: {exc}") from exc
    log_radii = np.log(poses.radii)
    return {"poses": poses, "costs": costs, "charged": charged, "log_radii": log_radii,
            "shell_log_radii": [float(log_radii[poses.shells == s].mean()) for s in range(SHELL_COUNT)],
            "hashes": {"poses": fc.sha256_file(poses_p), "costs": fc.sha256_file(costs_p)}}


def unit_name(mesh: str, split: str) -> str:
    return f"{mesh}/{split}"


def gate_rows(cells: Mapping[str, Mapping[str, Mapping[str, Any]]], meshes: Sequence[str]) -> List[Dict[str, Any]]:
    """One row per mesh x split: the density-sized table with the best-single fallback, on the held-out views."""
    """The deciding rows: one per mesh x split, with the unit's kind, its limit and excess_vs_limit (the criterion)."""
    return gate_reading(cells, meshes)["rows"]


def gate_reading(cells: Mapping[str, Mapping[str, Mapping[str, Any]]], meshes: Sequence[str]) -> Dict[str, Any]:
    """The accepted gate (item 64) on the measured units: per-unit limits, rows, pass count."""
    return T.gate_reading(gate_units(cells, meshes), gain_max_ratio=float(PROPOSAL["gain_max_ratio"]),
                          harm_max_ratio=float(PROPOSAL["harm_max_ratio"]),
                          do_no_harm_splits=PROPOSAL["do_no_harm_splits"])


def gate_units(cells: Mapping[str, Mapping[str, Mapping[str, Any]]], meshes: Sequence[str]) -> List[Dict[str, Any]]:
    return [{"unit": unit_name(mesh, split), "split": split,
             "ratio_vs_best_single": float(cells[mesh][split]["ratio_vs_best_single"]),
             "no_headroom": bool(cells[mesh][split]["headroom"]["no_headroom"])}
            for mesh in meshes for split in SPLITS]


def member_prices() -> List[Optional[float]]:
    """Each member's recorded ms per composite unit (idea 55, measured on the bunny), or None when none is recorded.
    The config's alias prices the default SAH as flatbvh-sah."""
    spec = CFG["timing"]["prices"]
    out: List[Optional[float]] = []
    for name in MEMBERS:
        price = D.unit_prices(PRICES, [name], spec["key_format"], spec.get("alias"))
        out.append(None if price is None else float(price[0]))
    return out


def lookup_command(exe: Path, poses: Path, rows: int, table: Path, single: int, prefix: Path) -> List[str]:
    t = CFG["timing"]
    return D.timing_command(exe, poses=poses, rows=rows, arms=[("table", D.arm_spec("table")), ("single", D.arm_spec("single"))],
                            out_prefix=prefix, table=table, fallback=single, warmup=int(t["warmup"]),
                            repeats=int(t["repeats"]), inner=int(t["inner"]), order_seed=int(t["order_seed"]),
                            dump_answers=True)


def _fmt(value: Any, digits: int = 5) -> str:
    return "n/a" if value is None or not np.isfinite(float(value)) else f"{float(value):.{digits}f}"


# -- stages -----------------------------------------------------------------------------

def inputs_stage() -> Stage:
    def fn(ctx: Context):
        check_pin("panel_scores_sha256", PANEL_SCORES)
        check_pin("decision_timing_sha256", T.DECISION_TIMING)
        if not PIN_RE.match(str(CFG["pins"]["tool_sha256"])):
            raise fc.StepFailed("config pin 'tool_sha256' is not empty and not a 64-character sha256")
        hashes: Dict[str, Any] = {}
        for mesh in ctx.p["meshes"]:
            check_mesh(mesh)
            data = load_mesh(mesh)
            hashes[mesh] = dict(data["hashes"], charged_entries=data["charged"])
            ctx.metrics[f"charged_entries_{mesh}"] = float(data["charged"])
        ctx.metrics["views_per_mesh"] = float(SHELL_COUNT * DIRS)
        ctx.metrics["meshes"] = float(len(ctx.p["meshes"]))
        return {"inputs": hashes}
    return Stage("inputs", fn, "idea 72's recorded pose lists and per-view costs, the mesh sha256, the pins")


def headroom_stage() -> Stage:
    """Before any table: is there anything to win? The training ceiling decides the mark; no held-out cost decides."""
    def fn(ctx: Context):
        rooms: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.p["meshes"]:
            data = load_mesh(mesh)
            rooms[mesh] = {}
            for split in SPLITS:
                train, held = C.split_views(data["poses"], split)
                room = T.headroom(data["costs"], train, held, float(CFG["min_headroom"]))
                room["best_single_name"] = MEMBERS[room["best_single"]]
                rooms[mesh][split] = room
                ctx.metrics[f"ceiling_train_{mesh}_{split}"] = round(float(room["ceiling_train"]), 6)
                ctx.metrics[f"ceiling_heldout_{mesh}_{split}"] = round(float(room["ceiling_heldout"]), 6)
                print(f"{mesh} {split}: ceiling / best single {room['ceiling_train']:.5f} (training), "
                      f"{room['ceiling_heldout']:.5f} (held-out){' NO HEADROOM' if room['no_headroom'] else ''}", flush=True)
        ctx.metrics["no_headroom_units"] = float(sum(r["no_headroom"] for m in rooms.values() for r in m.values()))
        path = ctx.stage_dir / "headroom.json"
        path.write_text(json.dumps(rooms, indent=1), encoding="utf-8")
        return {"headroom": path.relative_to(ctx.root).as_posix()}
    return Stage("headroom", fn, "per mesh x split: per-view ceiling / best single, before any table; no-headroom marks")


def score_stage() -> Stage:
    def fn(ctx: Context):
        cells: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for mesh in ctx.p["meshes"]:
            data = load_mesh(mesh)
            poses = data["poses"]
            cells[mesh] = {}
            for split in SPLITS:
                train, held = C.split_views(poses, split)
                res = T.evaluate_unit(data["costs"], poses.directions, data["log_radii"], train, held,
                                      data["shell_log_radii"], per_sides=SIZING["per_sides"],
                                      band_counts=SIZING["band_counts"], min_views_per_key=int(SIZING["min_views_per_key"]),
                                      max_empty_share=float(SIZING["max_empty_share"]),
                                      fixed_per_side=int(CFG["fixed_per_side"]), min_headroom=float(CFG["min_headroom"]))
                sized = res["sized"]
                groups = K.direction_ids(held, DIRS)
                draws = K.split_bootstrap_draws(len(np.unique(groups)), int(ctx.p["resamples"]), int(CFG["bootstrap_seed"]))
                ratio, low, high = K.ratio_ci(sized["rows"]["cost"], res["single_cost"], groups, draws, float(CFG["ci_level"]))
                stem = f"{mesh}__{split}"
                table_path = ctx.stage_dir / f"{stem}.table"
                poses_path = ctx.stage_dir / f"{stem}__poses.f32"
                rows_path = ctx.stage_dir / f"{stem}__rows.npz"
                D.write_grid_table(table_path, D.GridTable(res["size"]["per_side"], res["edges"], res["entries"]))
                D.write_poses_f32(poses_path, poses.directions[held], data["log_radii"][held])
                np.savez(rows_path, heldout=held, cost=sized["rows"]["cost"], picks=sized["rows"]["picks"],
                         single_cost=res["single_cost"])
                cell = {"ratio_vs_best_single": ratio, "ci_low": low, "ci_high": high,
                        "best_single": int(res["best_single"]), "best_single_name": MEMBERS[res["best_single"]],
                        "headroom": res["headroom"], "size": res["size"], "shares": sized["shares"],
                        "answered_keys": sized["answered_keys"], "picks_by_column": sized["picks_by_column"],
                        "nearest_vs_best_single": res["nearest"]["ratio_vs_best_single"],
                        "nearest_shares": res["nearest"]["shares"],
                        "fixed_vs_best_single": res["fixed"]["ratio_vs_best_single"],
                        "table_vs_default_sah": res["table_vs_default_sah"],
                        "single_vs_default_sah": res["single_vs_default_sah"],
                        "train_views": int(len(train)), "heldout_views": int(len(held)),
                        "files": {"table": table_path.relative_to(ctx.root).as_posix(),
                                  "poses": poses_path.relative_to(ctx.root).as_posix(),
                                  "rows": rows_path.relative_to(ctx.root).as_posix()}}
                cells[mesh][split] = cell
                ctx.metrics[f"ratio_vs_best_single_{mesh}_{split}"] = round(float(ratio), 6)
                ctx.metrics[f"ci_high_{mesh}_{split}"] = round(float(high), 6)
                ctx.metrics[f"table_share_{mesh}_{split}"] = round(float(sized["shares"]["table"]), 4)
                ctx.metrics[f"table_keys_{mesh}_{split}"] = float(res["size"]["density"]["keys"])
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"members": list(MEMBERS), "cells": cells}, indent=1), encoding="utf-8")
        return {"scores": path.relative_to(ctx.root).as_posix()}
    return Stage("score", fn, "per mesh x split: size the table from the training density, fit, score held-out views, CI")


def timing_stage() -> Stage:
    """The per-view decision, native: the table lookup against the constant answer, by idea 141's tool. A missing
    tool is INCOMPLETE: the lookup time is part of what this idea reports, and none is invented."""
    def fn(ctx: Context):
        exe = D.tool_path(fc.REPO)
        if not exe.is_file():
            raise Incomplete(f"{rel(exe)} is not built (playground/141_selection_calibrated_fallback/cpp/build_tool.bat); "
                             "the lookup is not timed, so nothing is counted")
        check_pin("tool_sha256", exe)
        cells = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))["cells"]
        prices = member_prices()
        timed: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.p["meshes"]:
            timed[mesh] = {}
            for split in SPLITS:
                cell = cells[mesh][split]
                table_path, poses_path = ctx.root / cell["files"]["table"], ctx.root / cell["files"]["poses"]
                with np.load(ctx.root / cell["files"]["rows"]) as z:
                    cost, picks, single_cost = z["cost"], z["picks"], z["single_cost"]
                rows, single = int(len(picks)), int(cell["best_single"])
                prefix = ctx.stage_dir / f"{mesh}__{split}"
                fc.run(lookup_command(exe, poses_path, rows, table_path, single, prefix), log=Path(f"{prefix}.log"))
                summary = D.read_summary(Path(f"{prefix}_summary.csv"))
                expected, _ = D.lookup(D.read_grid_table(table_path), *D.poses_from_f32(poses_path), single)
                answers = D.read_answers(prefix, "table", rows)
                if not np.array_equal(answers, expected):
                    raise fc.StepFailed(f"{mesh} {split}: the tool's table answers differ from the Python lookup on "
                                        f"{int((answers != expected).sum())} of {rows} views")
                table_ns = float(summary["table"]["median_ns_per_view"])
                single_ns = float(summary["single"]["median_ns_per_view"])
                entry: Dict[str, Any] = {"table_ns_per_view": table_ns, "single_ns_per_view": single_ns,
                                         "float32_pick_changes": int((expected != picks).sum()), "counted": None,
                                         "counted_note": "not timed: no recorded time per unit for this mesh"}
                if mesh in CFG["timing"]["priced_meshes"]:
                    priced = T.priced_inputs(picks, single, prices)
                    if priced is None:
                        entry["counted_note"] = ("not available: a structure the table or the baseline uses has no "
                                                 "recorded time per unit")
                    else:
                        price, compact, single_c = priced
                        entry["counted"] = D.counted_ratio(cost, compact, single_cost, single_c, price, table_ns, single_ns)
                        entry["counted_note"] = "idea 55's recorded time per unit; the default SAH priced as flatbvh-sah"
                        ctx.metrics[f"counted_ratio_{mesh}_{split}"] = round(float(entry["counted"]["counted_ratio"]), 6)
                ctx.metrics[f"lookup_ns_{mesh}_{split}"] = round(table_ns, 2)
                timed[mesh][split] = entry
        path = ctx.stage_dir / "timing.json"
        path.write_text(json.dumps(timed, indent=1), encoding="utf-8")
        return {"timing": path.relative_to(ctx.root).as_posix()}
    return Stage("timing", fn, "idea 141's tool: table lookup vs constant answer, ns per view; counted ratio where priced")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        cells = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))["cells"]
        timed = json.loads((ctx.root / ctx.out["timing"]).read_text(encoding="utf-8"))
        meshes = list(ctx.p["meshes"])
        rows = gate_rows(cells, meshes)
        result = GATE_SPEC.evaluate(rows, expected=len(meshes) * len(SPLITS))
        reading = gate_reading(cells, meshes)
        original = T.original_reading(gate_units(cells, meshes), MAX_RATIO)
        kinds = {r["unit"]: r for r in reading["rows"]}
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} mesh x split units pass**", "",
                 "A key with no (or too few) training views takes the best single structure, so a held-out region with "
                 "no training view scores exactly 1.0. The gate reads that as do-no-harm (limit 1.0); a unit with "
                 "headroom on interleaved must reach 0.97. The headroom mark reads training views only.", "",
                 "| mesh | split | best single | table / best single [95 % CI] | kind | limit | gate | table / default SAH | "
                 "share from the table | share from the best single | held-out views |",
                 "|---|---|---|---:|---|---:|---|---:|---:|---:|---:|"]
        for mesh in meshes:
            for split in SPLITS:
                c = cells[mesh][split]
                unit_row = kinds[unit_name(mesh, split)]
                ok = "pass" if unit_row["passes"] else "fail"
                lines.append(f"| {mesh} | {split} | `{c['best_single_name']}` | {_fmt(c['ratio_vs_best_single'])} "
                             f"[{_fmt(c['ci_low'])}, {_fmt(c['ci_high'])}] | {unit_row['kind']} | {unit_row['bound']:.2f} | "
                             f"{ok} | {_fmt(c['table_vs_default_sah'])} | "
                             f"{c['shares']['table']:.3f} | {c['shares']['best_single']:.3f} | {c['heldout_views']} |")
        lines += ["", "## Original gate reading (idea 65's criterion, not the verdict)", "",
                  f"Original gate: {ORIGINAL_GATE}.", "",
                  f"**Original gate reading: {original['reading']} - {original['passed']}/{original['total']} units would "
                  "pass** (reported; the verdict above is the accepted gate's, owner_decisions item 64). Under it a "
                  "correct best-single fallback (exactly 1.0) fails.", "",
                  f"| unit | table / best single | original reading (<= {MAX_RATIO:.2f}) |", "|---|---:|---|"]
        for r in original["rows"]:
            lines.append(f"| {r['unit']} | {_fmt(r['ratio_vs_best_single'])} | {'pass' if r['passes'] else 'fail'} |")
        lines += ["", "## Headroom, measured first", "",
                  f"Per-view ceiling / best single. The training-view value decides the mark (above "
                  f"{1.0 - float(CFG['min_headroom']):.2f}: no headroom); the held-out value is reported.", "",
                  "| mesh | split | ceiling (training views) | ceiling (held-out views) | mark |", "|---|---|---:|---:|---|"]
        for mesh in meshes:
            for split in SPLITS:
                h = cells[mesh][split]["headroom"]
                lines.append(f"| {mesh} | {split} | {_fmt(h['ceiling_train'])} | {_fmt(h['ceiling_heldout'])} | "
                             f"{'NO HEADROOM' if h['no_headroom'] else 'headroom'} |")
        none = [unit_name(m, s) for m in meshes for s in SPLITS if cells[m][s]["headroom"]["no_headroom"]]
        lines += ["", ("Units with no headroom (reported, not hidden): " + ", ".join(none) + ".") if none
                  else "Every unit has headroom on its training views.", "",
                  "## Table size, from the training density", "",
                  f"Rule: the most keys with the 10th percentile of training views per non-empty key >= "
                  f"{SIZING['min_views_per_key']} and at most {float(SIZING['max_empty_share']):.0%} of keys empty. "
                  "No cost is read to size the table.", "",
                  "| mesh | split | cells per side | bands | keys | rule met | training views per key min / median / max | "
                  "keys with no training view | keys that answer |", "|---|---|---:|---:|---:|---|---|---:|---:|"]
        for mesh in meshes:
            for split in SPLITS:
                c = cells[mesh][split]
                d = c["size"]["density"]
                lines.append(f"| {mesh} | {split} | {c['size']['per_side']} | {c['size']['bands']} | {d['keys']} | "
                             f"{'yes' if c['size']['rule_met'] else 'NO (smallest table taken)'} | "
                             f"{d['views_per_key_min']} / {d['views_per_key_median']:.1f} / {d['views_per_key_max']} | "
                             f"{d['empty_keys']} ({d['empty_share']:.1%}) | {c['answered_keys']} |")
        lines += ["", "## Reported arms (not gated)", "",
                  "`nearest fill`: the same size, every non-empty key answers and an empty key takes the nearest answered "
                  "cell of its band (idea 65's rule). `idea 65's table`: 96 cells, one band, nearest fill.", "",
                  "| mesh | split | sized + best-single fallback (gated) | sized + nearest fill | idea 65's table |",
                  "|---|---|---:|---:|---:|"]
        for mesh in meshes:
            for split in SPLITS:
                c = cells[mesh][split]
                lines.append(f"| {mesh} | {split} | {_fmt(c['ratio_vs_best_single'])} | "
                             f"{_fmt(c['nearest_vs_best_single'])} | {_fmt(c['fixed_vs_best_single'])} |")
        lines += ["", "## The lookup, timed and counted", "",
                  "Median ns per view from idea 141's `nosp_x141_decision_timing` (native, one lookup per view; `single` "
                  "is the constant answer in the same loop). Counted ratio: (walk + lookup) / (best single's walk + "
                  "constant), each view's counted cost priced at its structure's recorded time per unit.", "",
                  "| mesh | split | table lookup ns | constant ns | walk ratio | counted ratio (walk + lookup) | "
                  "lookup share of the time | note |", "|---|---|---:|---:|---:|---:|---:|---|"]
        for mesh in meshes:
            for split in SPLITS:
                t = timed[mesh][split]
                k = t["counted"]
                lines.append(f"| {mesh} | {split} | {t['table_ns_per_view']:.1f} | {t['single_ns_per_view']:.1f} | "
                             f"{_fmt(k['walk_ratio']) if k else 'n/a'} | {_fmt(k['counted_ratio']) if k else 'n/a'} | "
                             f"{_fmt(k['decision_share'], 6) if k else 'n/a'} | {t['counted_note']} |")
        skipped = [f"- `{mesh}`: not measured. {why}" for mesh, why in CFG["not_measured"].items()]
        lines += ["", "## Not measured", "", *skipped, "",
                  "## What this does not say", "",
                  "- Costs are idea 72's recorded counts (240 directions x 6 shells per mesh), not re-measured and not "
                  "timed. Idea 65 had 1000 directions on 3 meshes, so the table here is smaller where the data is thinner.",
                  "- The time per unit is idea 55's, measured on the bunny with its own builds; only the bunny is priced.",
                  "- The memory of the structures the table can pick and their one-time builds are not counted.",
                  "- The per-view ceiling tries every structure on the same views; no table can beat it.",
                  f"- Unit kinds of the gate: {sum(1 for r in kinds.values() if r['kind'] == 'gain')} gain, "
                  f"{sum(1 for r in kinds.values() if r['kind'] == 'do_no_harm')} do-no-harm.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        ctx.metrics["original_gate_reading_passed"] = float(original["passed"])
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec); idea 65's original gate reading beside it")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(config=CFG),
        full=dict(meshes=list(MESHES), resamples=int(CFG["bootstrap_resamples"])),
        # Quick: the first meshes of the panel and 200 resamples. Wiring only, never a verdict.
        quick=dict(meshes=list(MESHES)[:int(CFG["quick_meshes"])], resamples=int(CFG["quick_bootstrap_resamples"])),
    ),
    stages=[inputs_stage(), headroom_stage(), score_stage(), timing_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
