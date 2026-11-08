"""
Idea 71 - the owner's swap: k-means picks one prebuilt structure per region of view directions, on the shared pipeline.
Plan: .ignore/implementation/plan_merge_ideas_66_70.md (section 0 and idea 71).

Idea 65 measured seven structures on every view of the bunny and two dragons; its recorded outputs are the inputs
here, with SAH as column 0. Two choosers see the same training views: the best single column (lowest pooled cost)
and k-means (64 clusters over direction and log radius, each cluster keeping its lowest-cost column). A held-out
view goes to its nearest centre and pays that column's cost. Nothing is built, traced or trained here; the costs
are counted, not timed.

    inputs   check idea 65's pose lists and sidecars, the cached datasets, the dragons' mesh sha256; record sha256
    score    per mesh, split and seed: fit on training views, score the held-out views, bootstrap CI over directions
    summary  the gate (worst of the seeds per mesh), plus the per-seed table and the bunny's time-priced reading

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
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
import swap_core as Q  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "swap.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
SPLITS: Tuple[str, ...] = tuple(CFG["splits"])
SEEDS: Tuple[int, ...] = tuple(int(s) for s in CFG["seeds"])
ENTRANTS: Tuple[str, ...] = tuple(CFG["entrants"])
COLUMNS: Tuple[str, ...] = (CFG["default_column"],) + ENTRANTS   # column 0 is the default SAH tree
GATED = CFG["gated_split"]
DIRS = int(CFG["directions_per_shell"])
SHELL_COUNT = len(CFG["shells"].split(","))
BOUND = float(CFG["gate_bound"])
UPSTREAM = fc.OUTPUT / CFG["upstream"]["idea"] / CFG["upstream"]["run"]
TIMING_VERDICT = fc.OUTPUT / CFG["timing"]["idea"] / CFG["timing"]["verdict"]

GATE = ("for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out "
        "unseen directions (cap_holdout), pooled k-means-pick cost / pooled best-single-structure cost < 1, and the "
        "upper bound of its 95 % bootstrap CI, resampling whole directions, < 1")

DECLARED = ("Gate written in .ignore/implementation/plan_merge_ideas_66_70.md (idea 71, round 12), before any code "
            "or run; its bound is CFG gate_bound")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_best_single", "<", BOUND),
              Criterion("ratio_vs_best_single_ci_upper", "<", BOUND)),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3)",
    min_units=len(MESHES),
    baseline_nested=True,
    baseline="the best single structure: the column with the lowest pooled cost over the same training views; "
             "the worst of the 3 k-means seeds on cap_holdout is the mesh's row",
    notes="k-means picks one prebuilt structure per region of view directions; counted composites from idea 65's "
          "recorded per-view costs; SAH and the per-view ceiling are reported beside it; declared in the plan "
          "before any code or run")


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
    keep = Q.direction_keep(len(sah), DIRS, stride)
    directions = full.directions[keep]
    radii = full.radii[keep]
    poses = C.Poses(view_ids=np.arange(len(keep), dtype=np.int64), directions=directions, radii=radii,
                    shells=full.shells[keep])
    return {"poses": poses,
            "keys": Q.view_keys(directions, radii),
            "costs": Q.clean_table(table.costs[keep], sah[keep]),
            "directions": (keep % DIRS).astype(np.int64)}


def recorded_unit_prices() -> Optional[np.ndarray]:
    """(1 + E,) time per composite unit in COLUMNS order, from idea 55's recorded key metrics. The default SAH
    column is priced at flatbvh-sah's time. None when idea 55 records no time for every entrant (then absent)."""
    if not TIMING_VERDICT.is_file():
        return None
    metrics = json.loads(TIMING_VERDICT.read_text(encoding="utf-8")).get("key_metrics", {})
    fmt = CFG["timing"]["key_format"]
    times = {e: metrics.get(fmt.format(entrant=e)) for e in ENTRANTS}
    if any(v is None for v in times.values()):
        return None
    values = [times["flatbvh-sah"]] + [times[e] for e in ENTRANTS]
    return np.array([float(v) for v in values], dtype=np.float64)


# -- stages -----------------------------------------------------------------------------

def inputs_stage() -> Stage:
    def fn(ctx: Context):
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
    return Stage("inputs", fn, "idea 65's pose lists and sidecars, the cached datasets, the dragons' mesh sha256")


def score_stage() -> Stage:
    def fn(ctx: Context):
        stride = int(ctx.p["stride"])
        prices = recorded_unit_prices()
        cells: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for mesh in MESHES:
            data = load_mesh(mesh, stride)
            cells[mesh] = {}
            for split in SPLITS:
                train, held = split_masks(data["poses"], split)
                cells[mesh][split] = {}
                for seed in SEEDS:
                    res = Q.evaluate(data["keys"], data["costs"], data["directions"], train, held, seed,
                                     k=int(ctx.p["k_clusters"]), iters=int(CFG["kmeans_iters"]))
                    rows = res.pop("rows")
                    groups = rows["directions"]
                    draws = K.split_bootstrap_draws(len(np.unique(groups)), int(ctx.p["resamples"]),
                                                    int(CFG["bootstrap_seed"]))
                    ratio, low, high = K.ratio_ci(rows["kmeans_cost"], rows["single_cost"], groups, draws,
                                                  float(CFG["ci_level"]))
                    res.update({"ci_point": ratio, "ci_low": low, "ci_high": high})
                    if mesh == "bunny" and prices is not None:
                        res["time_priced_vs_single"] = Q.time_priced_ratio(
                            rows["kmeans_cost"], rows["picks"], rows["single_cost"], rows["single_column"], prices)
                    cells[mesh][split][str(seed)] = res
                    ctx.metrics[f"kmeans_vs_single_{mesh}_{split}_seed{seed}"] = round(float(res["kmeans_vs_single"]), 6)
                worst = worst_of([cells[mesh][split][str(s)]["kmeans_vs_single"] for s in SEEDS])
                ctx.metrics[f"kmeans_vs_single_worst_{mesh}_{split}"] = round(float(worst), 6)
        payload = {"inputs": ctx.out["inputs"], "unit_prices_ms": None if prices is None else prices.tolist(),
                   "columns": list(COLUMNS), "cells": cells}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
        return {"scores": str(path)}
    return Stage("score", fn, "per mesh, split, seed: fit on training views, score held-out views, bootstrap CI")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        data = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        cells = data["cells"]
        rows = []
        for mesh in MESHES:
            seeds = [cells[mesh][GATED][str(s)] for s in SEEDS]
            rows.append({"unit": mesh,
                         "ratio_vs_best_single": worst_of([c["kmeans_vs_single"] for c in seeds]),
                         "ratio_vs_best_single_ci_upper": worst_of([c["ci_high"] for c in seeds])})
        result = GATE_SPEC.evaluate(rows, expected=len(MESHES))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "Gated row per mesh: the worst of the k-means seeds on cap_holdout, for the ratio and for the "
                 "upper bound of its CI.", "",
                 "| mesh | worst k-means / best single (gated) | worst CI upper (gated) | row ok |", "|---|---:|---:|---|"]
        for row in rows:
            ok = ("pass" if row["ratio_vs_best_single"] < BOUND and row["ratio_vs_best_single_ci_upper"] < BOUND
                  else "fail")
            lines.append(f"| {row['unit']} | {row['ratio_vs_best_single']:.5f} | "
                         f"{row['ratio_vs_best_single_ci_upper']:.5f} | {ok} |")
        lines += ["", "## Per split, seed (reported)", "",
                  "| mesh | split | seed | k-means / best single [95 % CI] | k-means / default SAH (dataset sahCost) | best single / default SAH (dataset sahCost) | "
                  "per-view ceiling / best single | empty clusters | held-out views |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for mesh in MESHES:
            for split in SPLITS:
                for seed in SEEDS:
                    c = cells[mesh][split][str(seed)]
                    lines.append(f"| {mesh} | {split} | {seed} | {c['kmeans_vs_single']:.5f} "
                                 f"[{c['ci_low']:.5f}, {c['ci_high']:.5f}] | {c['kmeans_vs_sah']:.5f} | "
                                 f"{c['single_vs_sah']:.5f} | {c['ceiling_vs_single']:.5f} | "
                                 f"{c['empty_clusters']} | {c['heldout_views']} |")
        lines += ["", "## Structures picked on the held-out views (share)", "",
                  "| mesh | split | seed | best single | picks |", "|---|---|---:|---|---|"]
        for mesh in MESHES:
            for split in SPLITS:
                for seed in SEEDS:
                    c = cells[mesh][split][str(seed)]
                    total = sum(c["picks_by_column"])
                    picks = ", ".join(f"`{COLUMNS[i]}` {n / total:.3f}"
                                      for i, n in enumerate(c["picks_by_column"]) if n)
                    lines.append(f"| {mesh} | {split} | {seed} | `{COLUMNS[c['single_column']]}` | {picks} |")
        timed = [f"- bunny, {split}, seed {seed}: k-means / best single, each view's counted cost at idea 55's "
                 f"recorded time per unit: {cells['bunny'][split][str(seed)]['time_priced_vs_single']:.5f}"
                 for split in SPLITS for seed in SEEDS
                 if 'time_priced_vs_single' in cells['bunny'][split][str(seed)]]
        lines += ["", "## Time-priced reading (reported, not gated)", ""]
        lines += (timed or ["- not available: idea 55 records no time for every entrant, so nothing is priced."])
        lines += ["- The default SAH column is priced at flatbvh-sah's recorded time per unit.",
                  "- dragon_res4 and dragon_res3: **not timed**. `spp_build_timer` has no mesh option.", "",
                  "## What this does not say", "",
                  "- The memory of all eight structures and their one-time builds are **not counted**. A k-means "
                  "pick needs every structure it can choose to be stored.",
                  "- Costs are counted composites from idea 65's recorded per-view costs, not timed (except the "
                  "bunny's reading above).",
                  "- The per-view ceiling is found by trying every column on the same held-out views. No pick can "
                  "beat it.",
                  "- The baseline is the best single column, chosen on the training views. The default SAH (dataset sahCost) is reported beside it, not flatbvh-sah.",
                  "- interleaved holds out whole directions too; it is reported, not gated.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(config=CFG, shells=CFG["shells"]),
        full=dict(stride=1, k_clusters=int(CFG["k_clusters"]), resamples=int(CFG["bootstrap_resamples"])),
        # Quick: every 5th direction, 8 clusters and 200 resamples. Wiring only, never a verdict.
        quick=dict(stride=int(CFG["quick_stride"]), k_clusters=int(CFG["quick_k_clusters"]),
                   resamples=int(CFG["quick_bootstrap_resamples"])),
    ),
    stages=[inputs_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
