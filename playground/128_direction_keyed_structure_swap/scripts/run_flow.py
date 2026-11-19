"""
Idea 128 - idea 71's swap with idea 65's direction-cell keying in place of k-means on position, on the shared pipeline.
Plan: .ignore/implementation/plan_direction_keyed_structure_swap.md (declared, owner_decisions item 36, 2026-11-15).

Idea 71 clusters camera positions with k-means and gave one structure per cluster; it failed (1 of 3 meshes). Idea 65
keys a table by view-direction cells on the sphere. Here the cell table picks the structure: a view takes the column its
direction cell kept on the training views. The gate is idea 71's, unchanged. The k-means arm is idea 71's recorded
scores, reported beside it, not gated. Nothing is built, traced or trained; the costs are counted, not timed.

    inputs   idea 65's pose lists and sidecars, the cached datasets, the dragons' mesh sha256; the pins
    score    per mesh and split: fit the direction table on training views, score the held-out views, bootstrap CI
    summary  the gate (cap_holdout, every mesh), plus the reported arms, cell usage and the oracle per view

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: those folders hold modules and a run_flow.py too, and this idea's own must win.
for _other in ("46_per_view_selection_regret_loss", "56_classifier_vs_sah"):
    _path = _playground / _other / "scripts"
    if str(_path) not in sys.path:
        sys.path.append(str(_path))

import flow_common as fc  # noqa: E402  (puts tools/training on sys.path, through selector_core)
import selector_core as C  # noqa: E402
import nosp_schema as N  # noqa: E402
import classifier_core as K  # noqa: E402
import direction_keyed_swap_core as Q  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "direction_swap.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
SPLITS: Tuple[str, ...] = tuple(CFG["splits"])
ENTRANTS: Tuple[str, ...] = tuple(CFG["entrants"])
GATED = CFG["gated_split"]
DIRS = int(CFG["directions_per_shell"])
SHELL_COUNT = len(CFG["shells"].split(","))
BOUND = float(CFG["gate_bound"])
PER_SIDE = int(CFG["cells_per_side"])
UPSTREAM = fc.OUTPUT / CFG["upstream"]["idea"] / CFG["upstream"]["run"]
KMEANS_ARM = fc.OUTPUT / CFG["kmeans_arm"]["idea"] / CFG["kmeans_arm"]["run"] / CFG["kmeans_arm"]["scores"]
PIN_RE = re.compile(r"^(|[0-9a-f]{64})$")

GATE = ("for every mesh (bunny, dragon_res4, dragon_res3), one value per mesh (the table draws no random numbers): on the "
        "held-out unseen directions (cap_holdout), pooled direction-cell pick cost / pooled best-single-structure cost "
        "< 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1")

DECLARED = ("declared, owner_decisions item 36, 2026-11-15 (plan_direction_keyed_structure_swap.md section 2): idea 71's "
            "gate with the direction-cell pick; its bound is CFG gate_bound")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_best_single", "<", BOUND),
              Criterion("ratio_vs_best_single_ci_upper", "<", BOUND)),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3)",
    min_units=len(MESHES),
    baseline_nested=True,
    baseline="the best single structure: the column with the lowest pooled cost over the same training views; the "
             "direction table draws no random numbers, so its one value is the mesh's row",
    notes="direction-cell table (idea 65's keying, 96 cells, fitted on training views) picks one prebuilt structure per "
          "view; counted composites from idea 65's recorded per-view costs; idea 71's k-means arm and the per-view "
          "ceiling are reported beside it; declared, owner_decisions item 36, 2026-11-15, before any code or run")


# -- helpers ----------------------------------------------------------------------------

def rel(path: Path) -> str:
    return path.relative_to(fc.REPO).as_posix()


def raw_eyes(path: Path) -> np.ndarray:
    """(N, 3) eye positions px, py, pz of idea 65's pose list, as written (not normalised)."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(ln for ln in f if not ln.startswith("#")))
    return np.array([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)


def dataset_eyes(rec: np.ndarray) -> np.ndarray:
    """(N, 3) eye positions posX, posY, posZ of a cached dataset's records."""
    pose = rec["pose"]
    return np.stack([pose["posX"], pose["posY"], pose["posZ"]], axis=1).astype(np.float64)


def dataset_path(mesh: str) -> Path:
    return fc.REPO / CFG["dataset_dir"] / CFG["datasets"][mesh]


def upstream_paths(mesh: str) -> Tuple[Path, Path]:
    """(pose list, sidecar) written by idea 65 for this mesh."""
    return (UPSTREAM / CFG["upstream"]["poses"].format(mesh=mesh),
            UPSTREAM / CFG["upstream"]["sidecar"].format(mesh=mesh))


def check_mesh(mesh: str) -> None:
    """The bunny is the default mesh, named by the dataset. A dragon's mesh file is checked by sha256."""
    entry = CFG["meshes"][mesh]
    if entry is None:
        return
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise Incomplete(f"{entry['path']} is missing (scripts/fetch_dragon.py installs it); {mesh} not measured")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")


def check_pins() -> None:
    """Every pin is empty (not yet filled) or 64 lowercase hex. A filled kmeans pin must match idea 71's scores file."""
    pins = CFG["pins"]
    for key, value in pins.items():
        if not PIN_RE.match(str(value)):
            raise fc.StepFailed(f"config pin {key!r} is not empty and not a 64-character sha256")
    if pins["kmeans_scores_sha256"]:
        if not KMEANS_ARM.is_file():
            raise Incomplete(f"pin set but idea 71's scores are missing at {rel(KMEANS_ARM)}")
        digest = fc.sha256_file(KMEANS_ARM)
        if digest != pins["kmeans_scores_sha256"]:
            raise fc.StepFailed(f"{rel(KMEANS_ARM)}: sha256 {digest}, pinned {pins['kmeans_scores_sha256']}")


def worst_of(values: Sequence[float]) -> float:
    """The largest value, or NaN when any value is NaN (no criterion accepts NaN)."""
    vals = [float(v) for v in values]
    if any(not np.isfinite(v) for v in vals):
        return float("nan")
    return max(vals)


def split_masks(poses: C.Poses, split: str) -> Tuple[np.ndarray, np.ndarray]:
    """(train, held-out) masks over the poses, from selector_core's fold definitions."""
    train_rows, held_rows = C.split_views(poses, split)
    train = np.zeros(len(poses.view_ids), dtype=bool)
    held = np.zeros(len(poses.view_ids), dtype=bool)
    train[train_rows] = True
    held[held_rows] = True
    return train, held


def load_mesh(mesh: str, stride: int) -> Dict[str, Any]:
    """Idea 65's pose list and sidecar, with the cached dataset's sahCost, restricted to every stride-th direction of
    each shell. Rows are paired by index (refused before if the counts differ). The kept views are renumbered 0..N-1,
    so a direction keeps one fold across its shells."""
    poses_p, side_p = upstream_paths(mesh)
    full = C.read_poses(poses_p)
    table = C.read_cost_table(side_p, ENTRANTS)
    C.pair_checked(full, table)
    _, rec = N.load_nosp_dataset(dataset_path(mesh))
    sah = rec["sahCost"].astype(np.float64)
    if len(sah) != len(full.view_ids):
        raise fc.StepFailed(f"{mesh}: dataset has {len(sah)} records, pose list {len(full.view_ids)}")
    keep = Q.SWAP.direction_keep(len(sah), DIRS, stride)
    directions = full.directions[keep]
    poses = C.Poses(view_ids=np.arange(len(keep), dtype=np.int64), directions=directions,
                    radii=full.radii[keep], shells=full.shells[keep])
    return {"poses": poses,
            "costs": Q.SWAP.clean_table(table.costs[keep], sah[keep]),
            "directions": directions,
            "direction_ids": (keep % DIRS).astype(np.int64)}


def kmeans_arm() -> Optional[Dict[str, Any]]:
    """Idea 71's recorded scores (its full run), read as the reported k-means arm. None when they are absent."""
    if not KMEANS_ARM.is_file():
        return None
    try:
        return json.loads(KMEANS_ARM.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# -- stages -----------------------------------------------------------------------------

def inputs_stage() -> Stage:
    def fn(ctx: Context):
        check_pins()
        hashes: Dict[str, Dict[str, str]] = {}
        for mesh in MESHES:
            check_mesh(mesh)
            poses_p, side_p = upstream_paths(mesh)
            data_p = dataset_path(mesh)
            for label, path in (("pose list", poses_p), ("sidecar", side_p), ("dataset", data_p)):
                if not path.is_file():
                    raise Incomplete(f"{mesh}: {label} missing at {rel(path)}; it is an output of idea 65's full run "
                                     "or a cached dataset, and this flow reads them without making them")
            poses = C.read_poses(poses_p)
            table = C.read_cost_table(side_p, ENTRANTS)
            C.pair_checked(poses, table)
            n = len(poses.view_ids)
            if n != SHELL_COUNT * DIRS:
                raise fc.StepFailed(f"{mesh}: {n} poses, expected {SHELL_COUNT} shells x {DIRS} directions")
            if not np.array_equal(poses.shells, np.arange(n, dtype=np.int64) // DIRS):
                raise fc.StepFailed(f"{mesh}: radii do not form {SHELL_COUNT} shells in record order")
            _, rec = N.load_nosp_dataset(data_p)
            if len(rec) != n:
                raise fc.StepFailed(f"{mesh}: dataset has {len(rec)} records, pose list {n}; the views do not pair")
            if rec.dtype.names is None or "pose" not in rec.dtype.names:
                raise fc.StepFailed(f"{mesh}: dataset records have no pose field")
            gap = float(np.abs(raw_eyes(poses_p) - dataset_eyes(rec)).max())
            ctx.metrics[f"eye_gap_{mesh}"] = gap
            if not gap <= float(CFG["eye_match_tolerance"]):
                raise fc.StepFailed(f"{mesh}: dataset eye positions differ from idea 65's poses by {gap} "
                                    f"(tolerance {CFG['eye_match_tolerance']}); the rows do not pair")
            hashes[mesh] = {"poses": fc.sha256_file(poses_p), "sidecar": fc.sha256_file(side_p),
                            "dataset": fc.sha256_file(data_p)}
        ctx.metrics["views_per_mesh"] = SHELL_COUNT * DIRS
        return {"inputs": hashes}
    return Stage("inputs", fn, "idea 65's pose lists and sidecars, the cached datasets, the dragons' mesh sha256, the pins")


def score_stage() -> Stage:
    def fn(ctx: Context):
        stride = int(ctx.p["stride"])
        cells: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for mesh in MESHES:
            data = load_mesh(mesh, stride)
            cells[mesh] = {}
            for split in SPLITS:
                train, held = split_masks(data["poses"], split)
                res = Q.evaluate(data["costs"], data["directions"], data["direction_ids"], train, held,
                                 per_side=PER_SIDE)
                rows = res.pop("rows")
                groups = rows["directions"]
                draws = K.split_bootstrap_draws(len(np.unique(groups)), int(ctx.p["resamples"]),
                                                int(CFG["bootstrap_seed"]))
                ratio, low, high = K.ratio_ci(rows["table_cost"], rows["single_cost"], groups, draws,
                                              float(CFG["ci_level"]))
                res.update({"ci_point": ratio, "ci_low": low, "ci_high": high})
                cells[mesh][split] = res
                ctx.metrics[f"table_vs_single_{mesh}_{split}"] = round(float(res["table_vs_single"]), 6)
                ctx.metrics[f"table_vs_single_ci_high_{mesh}_{split}"] = round(float(high), 6)
                ctx.metrics[f"oracle_vs_single_{mesh}_{split}"] = round(float(res["oracle_vs_single"]), 6)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"columns": ["default-sah", *ENTRANTS], "cells_per_side": PER_SIDE,
                                    "cells": cells}, indent=1), encoding="utf-8")
        return {"scores": path.relative_to(ctx.root).as_posix()}
    return Stage("score", fn, "per mesh and split: fit the direction table on training views, score held-out views, CI")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        data = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
        cells = data["cells"]
        rows = [{"unit": mesh,
                 "ratio_vs_best_single": float(cells[mesh][GATED]["table_vs_single"]),
                 "ratio_vs_best_single_ci_upper": float(cells[mesh][GATED]["ci_high"])}
                for mesh in MESHES]
        result = GATE_SPEC.evaluate(rows, expected=len(MESHES))
        arm = kmeans_arm()
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "The direction table draws no random numbers: one fit per mesh and split, so the gate takes one value "
                 "per mesh. A table equal to the constant best single gives a ratio of exactly 1 and cannot pass (< 1 "
                 "is strict).", "",
                 "| mesh | direction table / best single (gated) | CI upper (gated) | held-out views picked away from best single | row ok |",
                 "|---|---:|---:|---:|---|"]
        for row in rows:
            ok = ("pass" if row["ratio_vs_best_single"] < BOUND and row["ratio_vs_best_single_ci_upper"] < BOUND
                  else "fail")
            gc = cells[row["unit"]][GATED]
            away = 1.0 - gc["picks_by_column"][gc["single_column"]] / gc["heldout_views"]
            lines.append(f"| {row['unit']} | {row['ratio_vs_best_single']:.5f} | "
                         f"{row['ratio_vs_best_single_ci_upper']:.5f} | {away:.4f} | {ok} |")
        lines += ["", "## Per split (reported)", "",
                  "| mesh | split | table / best single [95 % CI] | table / default SAH | best single / default SAH | "
                  "oracle (per-view ceiling) / best single | cells with training views | views per cell min / median / max | "
                  "held-out cells unseen in training | empty cells | held-out views |",
                  "|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|"]
        for mesh in MESHES:
            for split in SPLITS:
                c = cells[mesh][split]
                lines.append(f"| {mesh} | {split} | {c['table_vs_single']:.5f} "
                             f"[{c['ci_low']:.5f}, {c['ci_high']:.5f}] | {c['table_vs_sah']:.5f} | "
                             f"{c['single_vs_sah']:.5f} | {c['oracle_vs_single']:.5f} | "
                             f"{c['cells_with_training_views']} of {c['cells_total']} | "
                             f"{c['views_per_cell_min']} / {c['views_per_cell_median']:.1f} / {c['views_per_cell_max']} | "
                             f"{c['heldout_cells_unseen_in_training']} | {c['empty_cells']} | {c['heldout_views']} |")
        lines += ["", "## Structures picked on the held-out views (count)", "",
                  "| mesh | split | best single | picks by column (default-sah, then entrants) |", "|---|---|---|---|"]
        for mesh in MESHES:
            for split in SPLITS:
                c = cells[mesh][split]
                picks = ", ".join(f"{name} {n}" for name, n in zip(data["columns"], c["picks_by_column"]))
                lines.append(f"| {mesh} | {split} | `{data['columns'][c['single_column']]}` | {picks} |")
        lines += ["", "## Reported arm: idea 71's k-means (recorded, not re-run)", ""]
        arm_lines: Optional[list] = None
        if arm is not None:
            try:
                arm_lines = ["| mesh | k-means / best single, worst of 3 seeds (cap_holdout) | CI upper, worst of 3 seeds | "
                             "direction table / k-means |", "|---|---:|---:|---:|"]
                for mesh in MESHES:
                    km = worst_of([arm["cells"][mesh][GATED][str(s)]["kmeans_vs_single"] for s in (1, 2, 3)])
                    km_hi = worst_of([arm["cells"][mesh][GATED][str(s)]["ci_high"] for s in (1, 2, 3)])
                    arm_lines.append(f"| {mesh} | {km:.5f} | {km_hi:.5f} | "
                                     f"{cells[mesh][GATED]['table_vs_single'] / km:.5f} |")
            except (KeyError, TypeError, ValueError, ZeroDivisionError):
                arm_lines = None
        if arm_lines is None:
            lines.append(f"- not available: idea 71's recorded k-means scores at {rel(KMEANS_ARM)} are missing or do not "
                         "have the expected seeds, so the k-means arm is not shown.")
        else:
            lines += arm_lines
        lines += ["", "## What this does not say", "",
                  "- The 96 cells are idea 65's value (4 per side), fixed before this run. They were not chosen on the "
                  "held-out views.",
                  "- The memory of the table and the 7 entrants' builds are **not counted**.",
                  "- Costs are counted composites from idea 65's recorded per-view costs, not timed. The time-priced "
                  "reading of idea 71 is not repeated here.",
                  "- The per-view ceiling is found by trying every column on the same held-out views. No pick can beat it.",
                  "- interleaved holds out whole directions too; it is reported, not gated.",
                  "- The direction keying and the 96 cells were picked after the auditor scored this exact table on the "
                  "same cap_holdout views (claim P). A PASS confirms a known number, not a fresh held-out test.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(config=CFG, cells_per_side=PER_SIDE, shells=CFG["shells"]),
        full=dict(stride=1, resamples=int(CFG["bootstrap_resamples"])),
        # Quick: every 5th direction and 200 resamples. Wiring only, never a verdict.
        quick=dict(stride=int(CFG["quick_stride"]), resamples=int(CFG["quick_bootstrap_resamples"])),
    ),
    stages=[inputs_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
