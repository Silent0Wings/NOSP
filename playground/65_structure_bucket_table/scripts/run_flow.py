"""
Idea 65 - a direction table that picks a structure per view, merging ideas 14 and 57, on the shared pipeline engine.
Plan: .ignore/implementation/plan_structure_bucket_table.md

Idea 14 measured every structure on every view; picking the cheapest per view is worth up to 5.7 % on the bunny,
but that is a ceiling, found by trying everything. Idea 57 switched between cached trees by camera direction with
no inference. This flow does the same for whole structures, on the bunny and two dragons. Per mesh:

    poses    nosp_datagen --dump-poses, from that mesh's bounds (idea 14's orbit)
    select   nosp_structsel: every structure on every pose, counted -> .nospstruct sidecar
    score    fit a 96-cell direction table and the best single structure on the training views of each split,
             then score both on the held-out views
    summary  the gate, plus SAH, the per-view ceiling, the CI and (bunny only) a time-priced reading

The owner declared the gate on 2026-11-08 (owner_decisions.md, round 10) before any code or run.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Tuple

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

import classifier_core as K  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import selector_core as C  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import table_core as T  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "table.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
SPLITS: Tuple[str, ...] = tuple(CFG["splits"])
ENTRANTS: Tuple[str, ...] = tuple(CFG["entrants"])
THREADS = max(1, os.cpu_count() or 1)
IDEA_55_VERDICT = fc.OUTPUT / "55_speed_quality_pareto_policy" / "full" / "verdict.json"

GATE = ("for every mesh (bunny, dragon_res4, dragon_res3) and every split (interleaved, cap_holdout): pooled table "
        "cost / pooled best-single-structure cost on the held-out views <= 0.97")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh x split",
    criteria=(Criterion("ratio_vs_best_single", "<=", CFG["gate_max_ratio"]),),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3) and every split",
    min_units=len(MESHES) * len(SPLITS),
    baseline="the single structure with the lowest pooled composite on the same training views, scored on the same "
             "held-out views; SAH (flatbvh-sah) and the per-view oracle reported beside it",
    notes="counted composite (node tests x 1.0 + triangle tests x 1.2); 96 direction cells fitted on training views "
          "only; declared by the owner 2026-11-08 (round 10) before any code or run")

DECLARED = "Gate declared by the owner on 2026-11-08 (owner_decisions.md, round 10), before any code or run"


def mesh_args(mesh: str) -> List[Any]:
    """The bunny is the tools' own SHA-checked default. Any other mesh is checked here, and passed by path."""
    entry = CFG["meshes"][mesh]
    if entry is None:
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise fc.StepFailed(f"{entry['path']} is missing (scripts/fetch_dragon.py installs it)")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def load(ctx: Context, mesh: str) -> Tuple[C.Poses, C.CostTable]:
    poses = C.read_poses(Path(ctx.out["poses"][mesh]))
    table = C.read_cost_table(Path(ctx.out["sidecars"][mesh]), ENTRANTS)
    C.pair_checked(poses, table)
    return poses, table


def score_split(poses: C.Poses, table: C.CostTable, split: str, directions: int, per_side: int, resamples: int,
                seed: int, level: float) -> Dict[str, Any]:
    """Fit on the split's training rows, score on its held-out rows. Every arm uses the same bootstrap draws."""
    train, heldout = C.split_views(poses, split)
    fitted = T.fit_table(table.costs, poses.directions, train, per_side)
    single = T.best_single(table.costs, train)
    allowed = T.eligible_entrants(table.costs, train)
    table_cost, picks = T.apply_table(fitted, table.costs, poses.directions, heldout)
    single_cost = table.costs[heldout, single]
    sah_cost = table.costs[heldout, ENTRANTS.index("flatbvh-sah")]
    oracle = T.oracle_costs(table.costs, heldout, allowed)
    groups = K.direction_ids(heldout, directions)
    draws = K.split_bootstrap_draws(len(np.unique(groups)), resamples, seed)
    vs_single, low, high = K.ratio_ci(table_cost, single_cost, groups, draws, level)
    used, counts = np.unique(picks, return_counts=True)
    return {"train_views": int(len(train)), "heldout_views": int(len(heldout)),
            "ratio_vs_best_single": vs_single, "ci_low": low, "ci_high": high,
            "table_vs_sah": K.pooled_ratio(table_cost, sah_cost), "single_vs_sah": K.pooled_ratio(single_cost, sah_cost),
            "oracle_vs_best_single": K.pooled_ratio(oracle, single_cost),
            "best_single": ENTRANTS[single], "empty_cells": fitted.empty_cells,
            "picks": {ENTRANTS[int(u)]: int(c) for u, c in zip(used, counts)},
            "rows": {"table": table_cost, "single": single_cost, "heldout": heldout, "picks": picks, "single_index": single}}


def time_priced(rows: Mapping[str, Any], unit_ms: Mapping[str, float]) -> float:
    """Table / best single with each view's counted cost priced at its structure's recorded time per unit."""
    price = np.array([unit_ms[e] for e in ENTRANTS], np.float64)
    table = float((rows["table"] * price[rows["picks"]]).sum())
    single = float((rows["single"] * price[rows["single_index"]]).sum())
    return table / single


def recorded_unit_times() -> Dict[str, float]:
    """Idea 55's measured ms per composite unit per structure, on the bunny. Empty when it has none recorded."""
    if not IDEA_55_VERDICT.is_file():
        return {}
    metrics = json.loads(IDEA_55_VERDICT.read_text(encoding="utf-8")).get("key_metrics", {})
    times = {e: metrics.get(f"ms_per_composite_unit_{e}") for e in ENTRANTS}
    return {k: float(v) for k, v in times.items() if v is not None} if all(v is not None for v in times.values()) else {}


# -- stages -----------------------------------------------------------------------------

def poses_stage() -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
        out: Dict[str, str] = {}
        want = int(ctx.p["views"]) * len(ctx.p["shells"].split(","))
        for mesh in MESHES:
            path = ctx.stage_dir / f"{mesh}_poses.csv"
            fc.run([exe, "--dump-poses", path, *mesh_args(mesh), "--views", str(ctx.p["views"]),
                    "--radius-scales", ctx.p["shells"], "--seed", str(ctx.p["datagen_seed"])],
                   log=ctx.stage_dir / f"{mesh}_dump_poses.log")
            if not path.is_file():
                raise fc.StepFailed(f"nosp_datagen wrote no pose list at {path}")
            count = len(C.read_poses(path).view_ids)
            if count != want:
                raise fc.StepFailed(f"{mesh}: pose list has {count} poses, expected {want}")
            out[mesh] = str(path)
        ctx.metrics["poses_per_mesh"] = want
        return {"poses": out}
    return Stage("poses", fn, "nosp_datagen --dump-poses per mesh, from its own bounds (idea 14's orbit)")


def select_stage() -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary("nosp_structsel.exe", "nosp_structsel (plan_per_view_structure_selection.md)")
        out: Dict[str, str] = {}
        for mesh in MESHES:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            fc.run([exe, "--poses", ctx.out["poses"][mesh], "--out", folder, *mesh_args(mesh), "--rays", str(ctx.p["rays"]),
                    "--threads", str(THREADS), "--bucket", str(CFG["bucket"]), "--depth", str(CFG["depth"]),
                    "--bins", str(CFG["bins"]), "--ct", str(CFG["ct"]), "--ci", str(CFG["ci"])],
                   log=folder / "structsel.log")
            side = folder / "structures.nospstruct"
            if not side.is_file():
                raise fc.StepFailed(f"nosp_structsel wrote no sidecar for {mesh}")
            out[mesh] = str(side)
        return {"sidecars": out}
    return Stage("select", fn, "nosp_structsel per mesh: every entrant on every pose -> .nospstruct sidecar")


def score_stage() -> Stage:
    def fn(ctx: Context):
        cells: Dict[str, Dict[str, Dict[str, Any]]] = {}
        unit_ms = recorded_unit_times()
        for mesh in MESHES:
            poses, table = load(ctx, mesh)
            cells[mesh] = {}
            for split in SPLITS:
                cell = score_split(poses, table, split, int(ctx.p["views"]), int(CFG["cells_per_side"]),
                                   int(ctx.p["resamples"]), int(CFG["bootstrap_seed"]), float(CFG["ci_level"]))
                rows = cell.pop("rows")
                if mesh == "bunny" and unit_ms:
                    cell["time_priced_vs_best_single"] = time_priced(rows, unit_ms)
                cells[mesh][split] = cell
                for key in ("ratio_vs_best_single", "ci_high", "table_vs_sah", "oracle_vs_best_single"):
                    ctx.metrics[f"{key}_{mesh}_{split}"] = round(float(cell[key]), 6)
                if "time_priced_vs_best_single" in cell:
                    ctx.metrics[f"time_priced_vs_best_single_{mesh}_{split}"] = round(float(cell["time_priced_vs_best_single"]), 6)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(cells, indent=1), encoding="utf-8")
        return {"scores": str(path)}
    return Stage("score", fn, "fit the table and the best single on training views, score on held-out views")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        cells = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        rows = [{"unit": f"{mesh}/{split}", "ratio_vs_best_single": cells[mesh][split]["ratio_vs_best_single"]}
                for mesh in MESHES for split in SPLITS]
        result = GATE_SPEC.evaluate(rows, expected=len(MESHES) * len(SPLITS))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "| mesh | split | best single | table / best single [95 % CI] | gate | table / SAH | per-view ceiling / best single | empty cells | held-out views |",
                 "|---|---|---|---:|---|---:|---:|---:|---:|"]
        for mesh in MESHES:
            for split in SPLITS:
                c = cells[mesh][split]
                ok = "pass" if c["ratio_vs_best_single"] <= CFG["gate_max_ratio"] else "fail"
                lines.append(f"| {mesh} | {split} | `{c['best_single']}` | {c['ratio_vs_best_single']:.5f} "
                             f"[{c['ci_low']:.5f}, {c['ci_high']:.5f}] | {ok} | {c['table_vs_sah']:.5f} | "
                             f"{c['oracle_vs_best_single']:.5f} | {c['empty_cells']} | {c['heldout_views']} |")
        timed = [(s, cells["bunny"][s]["time_priced_vs_best_single"]) for s in SPLITS if "time_priced_vs_best_single" in cells["bunny"][s]]
        lines += ["", "## Time-priced reading (reported, not gated)", ""]
        lines += ([f"- bunny, {s}: table / best single, each structure's counted cost at idea 55's recorded time per unit: {v:.5f}" for s, v in timed]
                  or ["- not available: idea 55 has no recorded time per structure."])
        lines += ["- dragon_res4 and dragon_res3: **not timed**. `spp_build_timer` has no mesh option.", "",
                  "## What this does not say", "",
                  "- The structures' memory and their one-time build are not counted.",
                  "- The per-view ceiling is found by trying everything on the same views; the table cannot exceed it.",
                  "- The baseline is one of the table's own choices. SAH is reported beside it.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(shells=CFG["shells"], datagen_seed=CFG["datagen_seed"], config=CFG),
        # Quick keeps a multiple of the interleave modulus, so a direction stays in one fold.
        full=dict(views=1000, rays=64, resamples=int(CFG["bootstrap_resamples"])),
        quick=dict(views=30, rays=16, resamples=200),
    ),
    stages=[poses_stage(), select_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
