"""
Idea 144 - idea 71's k-means structure swap, reworked (owner request, 2026-11-16), on the shared pipeline engine.
Plan: .ignore/implementation/plan_structure_kmeans_density.md

Idea 71 failed 1/3: 64 clusters on every mesh, no way to say "I do not know this view", and a gated region
(cap_holdout) with no training view at all. This flow keeps idea 71's inputs, columns, splits and seeds, and
changes how the pick is made and served:

    inputs    idea 65's pose lists and sidecars, the cached datasets, the dragons' mesh sha256, the pins
    headroom  per mesh and split: per-view ceiling / best single, on training and held-out views (reported first)
    density   training views per cluster (idea 71's k and the chosen k) and per direction cell (reported first)
    score     per mesh, split, seed: k from the density, Hamerly fit, abstain rule, the lookup table; three arms
    timing    the table lookup against the nearest-centre loop, timed by idea 141's tool; counted beside the gate
    summary   the gate (owner proposal accepted, item 64), idea 71's original gate reading, shares, density, headroom, timing

Nothing is built, traced or trained here; costs are idea 65's recorded counts. The timing stage calls idea 141's
tool and ends INCOMPLETE when it is not built.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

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
import kmeans_density_core as Q  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

D = Q.D        # idea 141's decision-timing contract (grid table, tool command, counted ratio), loaded by path
SWAP = Q.SWAP  # idea 71's swap_core, loaded by path

CONFIG = IDEA / "configs" / "kmeans_density.json"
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
RULE = CFG["gate_rule"]
ORIGINAL_GATE = CFG["original_gate"]["text"]
TIMING = CFG["timing"]
UPSTREAM = fc.OUTPUT / CFG["upstream"]["idea"] / CFG["upstream"]["run"]
TIMING_VERDICT = fc.OUTPUT / TIMING["idea"] / TIMING["verdict"]
PIN_RE = re.compile(r"^(|[0-9a-f]{64})$")
ARMS: Tuple[str, ...] = ("table", "exact", "kmeans71")

GATE = ("for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: a mesh with headroom "
        "(per-view ceiling at least 0.5 % under the best single on its interleaved training views) must have, on the "
        "seen directions (interleaved), pooled table-pick cost / pooled best-single-structure cost < 1 with the upper "
        "bound of its 95 % bootstrap CI < 1, and on the unseen directions (cap_holdout) a ratio <= 1.0 (do no harm); "
        "a mesh without headroom must have both ratios <= 1.0 and is reported as 'no headroom'")

DECLARED = ("gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 71's original gate is "
            "printed beside it as a reported reading and decides nothing")

# The limits differ per mesh (headroom or not), so each row carries three 0/1 metrics computed by
# kmeans_density_core.gate_reading with the limits of the sentence above; a NaN is never ok.
GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("seen_ok", ">=", 1.0),
              Criterion("seen_ci_ok", ">=", 1.0),
              Criterion("unseen_ok", ">=", 1.0)),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3)",
    min_units=len(MESHES),
    baseline_nested=True,
    baseline="the best single structure: the column with the lowest pooled cost over the same training views; the "
             "default SAH (dataset sahCost) is reported beside it",
    notes="k-means on (unit direction, log radius) with k chosen from the training density, fitted by exact Hamerly; "
          "a view outside every cluster's training footprint takes the best single; the pick is served from a "
          "direction-cell x distance-band table; counted composites from idea 65's recorded per-view costs; gated "
          "row = worst of 3 seeds per split; seen_ok / seen_ci_ok / unseen_ok are 1 when the mesh meets its limit "
          "(headroom: seen ratio < 1, seen CI upper < 1, unseen ratio <= 1.0; no headroom: both ratios <= 1.0, no "
          "CI asked); owner proposal accepted, owner_decisions item 64, 2026-11-16")

NOT_VERDICT = "original gate reading (idea 71's, not the verdict)"


def original_passes(row: Dict[str, Any]) -> bool:
    """Idea 71's criteria on its row: ratio < gate_bound and CI upper < gate_bound. A NaN fails. Reported only."""
    a, b = row["ratio_vs_best_single"], row["ratio_vs_best_single_ci_upper"]
    return bool(np.isfinite(a) and np.isfinite(b) and a < BOUND and b < BOUND)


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


def pin_errors(pins: Dict[str, str], digest_of: Any) -> List[str]:
    """Every pin is empty (not yet filled) or 64 lowercase hex, and a filled pin must match. `digest_of(key)` gives
    the current sha256 of what the pin names, or None when it does not exist."""
    errors: List[str] = []
    for key, value in pins.items():
        if not PIN_RE.match(str(value)):
            errors.append(f"config pin {key!r} is not empty and not a 64-character sha256")
        elif value:
            digest = digest_of(key)
            if digest is None:
                errors.append(f"pin {key!r} is set but what it names is missing")
            elif digest != value:
                errors.append(f"{key}: sha256 {digest}, pinned {value}")
    return errors


def _digest_of(key: str) -> Optional[str]:
    path = D.tool_path(fc.REPO) if key == "tool_sha256" else fc.REPO / key
    return fc.sha256_file(path) if path.is_file() else None


def check_pins() -> None:
    errors = pin_errors(CFG["pins"], _digest_of)
    if errors:
        raise fc.StepFailed("; ".join(errors))


def split_masks(poses: C.Poses, split: str) -> Tuple[np.ndarray, np.ndarray]:
    """(train, held-out) masks over the poses, from selector_core's fold definitions."""
    train_rows, held_rows = C.split_views(poses, split)
    train = np.zeros(len(poses.view_ids), dtype=bool)
    held = np.zeros(len(poses.view_ids), dtype=bool)
    train[train_rows] = True
    held[held_rows] = True
    return train, held


def load_mesh(mesh: str, stride: int) -> Dict[str, Any]:
    """Idea 65's pose list and sidecar, with the cached dataset's sahCost, restricted to every stride-th direction
    of each shell (idea 71's loading). Rows are paired by index (the inputs stage refuses differing counts). The
    kept views are renumbered 0..N-1, so a direction keeps one fold across its shells."""
    poses_p, side_p = upstream_paths(mesh)
    full = C.read_poses(poses_p)
    table = C.read_cost_table(side_p, ENTRANTS)
    C.pair_checked(full, table)
    _, rec = N.load_nosp_dataset(dataset_path(mesh))
    sah = rec["sahCost"].astype(np.float64)
    if len(sah) != len(full.view_ids):
        raise fc.StepFailed(f"{mesh}: dataset has {len(sah)} records, pose list {len(full.view_ids)}")
    keep = SWAP.direction_keep(len(sah), DIRS, stride)
    poses = C.Poses(view_ids=np.arange(len(keep), dtype=np.int64), directions=full.directions[keep],
                    radii=full.radii[keep], shells=full.shells[keep])
    return {"poses": poses,
            "keys": SWAP.view_keys(poses.directions, poses.radii),
            "costs": SWAP.clean_table(table.costs[keep], sah[keep]),
            "direction_ids": (keep % DIRS).astype(np.int64)}


def fit_params(ctx: Context) -> Dict[str, Any]:
    return dict(candidates=[int(k) for k in ctx.p["k_candidates"]], iters=int(CFG["kmeans_iters"]),
                min_views=int(ctx.p["min_views_per_cluster"]), abstain_factor=float(CFG["abstain_factor"]),
                per_side=int(CFG["table_cells_per_side"]), k_reference=int(ctx.p["k_reference"]))


def jsonable(value: Any) -> Any:
    """Plain JSON: numpy scalars and arrays become Python values, a NaN or an infinity becomes null."""
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return jsonable(value.tolist())
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value) if math.isfinite(float(value)) else None
    return value


def fmt(value: Any, digits: int = 5) -> str:
    return "n/a" if value is None or not math.isfinite(float(value)) else f"{float(value):.{digits}f}"


def nan(value: Any) -> float:
    return float("nan") if value is None else float(value)


def unit_file(folder: Path, mesh: str, split: str, seed: int, suffix: str) -> Path:
    return folder / f"{mesh}__{split}__seed{seed}{suffix}"


def original_rows(cells: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Idea 71's rows (the original gate, reported only): per mesh, the worst seed of the table arm on cap_holdout."""
    rows = []
    for mesh in MESHES:
        per_seed = [{"ratio": nan(cells[mesh][GATED][str(s)]["arms"]["table"]["vs_single"]),
                     "ci_high": nan(cells[mesh][GATED][str(s)]["ci"]["table"]["high"])} for s in SEEDS]
        rows.append(Q.original_row(mesh, per_seed))
    return rows


def gate_rows(cells: Dict[str, Any], headroom: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The deciding rows (owner proposal accepted, item 64): per mesh, the worst seed on the seen and on the unseen
    split, read with the mesh's limits (headroom or not)."""
    out = []
    for mesh in MESHES:
        worst = {}
        for split in (RULE["seen_split"], RULE["unseen_split"]):
            worst[split] = {"ratio": Q.worst_of([nan(cells[mesh][split][str(s)]["arms"]["table"]["vs_single"]) for s in SEEDS]),
                            "ci_high": Q.worst_of([nan(cells[mesh][split][str(s)]["ci"]["table"]["high"]) for s in SEEDS])}
        out.append(Q.gate_reading(mesh, worst[RULE["seen_split"]], worst[RULE["unseen_split"]],
                                  bool(headroom[mesh][RULE["seen_split"]]["train"]["no_headroom"]),
                                  float(RULE["harm_bound"])))
    return out


def timing_arms(has_centres: bool) -> List[Tuple[str, str]]:
    """The tool's arms: the table lookup (the shipped decision), the constant answer (the timer's floor), and, when
    a fit exists, the nearest-centre distance loop the table replaces (knn:1 over the centres)."""
    arms = [("table", D.arm_spec("table")), ("single", D.arm_spec("single"))]
    if has_centres:
        arms.append(("centre_loop", D.arm_spec("knn", 1)))
    return arms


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


def headroom_stage() -> Stage:
    """Measured first: what any per-view pick could win. A mesh with nothing to win is marked, never failed silently."""
    def fn(ctx: Context):
        out: Dict[str, Dict[str, Any]] = {}
        for mesh in MESHES:
            data = load_mesh(mesh, int(ctx.p["stride"]))
            out[mesh] = {}
            for split in SPLITS:
                train, held = split_masks(data["poses"], split)
                train_idx, held_idx = np.nonzero(train)[0], np.nonzero(held)[0]
                single = SWAP.best_single(data["costs"], train_idx)
                entry = {"best_single": COLUMNS[single],
                         "train": Q.headroom(data["costs"], train_idx, single, float(CFG["min_headroom"])),
                         "heldout": Q.headroom(data["costs"], held_idx, single, float(CFG["min_headroom"]))}
                out[mesh][split] = entry
                for part in ("train", "heldout"):
                    if math.isfinite(entry[part]["ceiling_vs_single"]):
                        ctx.metrics[f"ceiling_vs_single_{part}_{mesh}_{split}"] = round(entry[part]["ceiling_vs_single"], 6)
                print(f"{mesh} {split}: best single {COLUMNS[single]}, ceiling / single on training "
                      f"{fmt(entry['train']['ceiling_vs_single'])}, on held-out {fmt(entry['heldout']['ceiling_vs_single'])}"
                      f"{' (no headroom)' if entry['train']['no_headroom'] else ''}", flush=True)
        path = ctx.stage_dir / "headroom.json"
        path.write_text(json.dumps(jsonable(out), indent=1), encoding="utf-8")
        return {"headroom": path.relative_to(ctx.root).as_posix()}
    return Stage("headroom", fn, "per mesh and split: per-view ceiling / best single on training and held-out views")


def density_stage() -> Stage:
    """Reported before any pick is scored: training views per cluster (idea 71's k and the chosen k) and per
    direction cell. Reads keys and folds only, never a cost."""
    def fn(ctx: Context):
        p = fit_params(ctx)
        out: Dict[str, Dict[str, Any]] = {}
        for mesh in MESHES:
            data = load_mesh(mesh, int(ctx.p["stride"]))
            out[mesh] = {}
            for split in SPLITS:
                train, held = split_masks(data["poses"], split)
                x = data["keys"][train]
                entry: Dict[str, Any] = {"train_views": int(train.sum()), "heldout_views": int(held.sum()),
                                         "regions": Q.region_density(data["poses"].directions, train, held), "seeds": {}}
                for seed in SEEDS:
                    chosen = Q.choose_k(x, p["candidates"], seed, p["iters"], p["min_views"])
                    seed_entry: Dict[str, Any] = {"k": chosen["k"], "density_met": chosen["density_met"],
                                                  "tried": chosen["tried"], "chosen": None, "reference": None}
                    if chosen["fit"] is not None:
                        seed_entry["chosen"] = Q.cluster_density(chosen["fit"]["labels"], chosen["fit"]["k"])
                    if p["k_reference"] <= len(x):
                        ref = Q.fit_from_seed(x, p["k_reference"], seed, p["iters"])
                        seed_entry["reference"] = Q.cluster_density(ref["labels"], ref["k"])
                        ctx.metrics[f"views_per_cluster_mean_k{p['k_reference']}_{mesh}_{split}_seed{seed}"] = round(
                            seed_entry["reference"]["views_mean"], 2)
                    if chosen["k"] is not None:
                        ctx.metrics[f"k_{mesh}_{split}_seed{seed}"] = float(chosen["k"])
                    entry["seeds"][str(seed)] = seed_entry
                out[mesh][split] = entry
                r = entry["regions"]
                print(f"{mesh} {split}: {entry['train_views']} training views, {r['cells_with_training_views']} of "
                      f"{r['cells_total']} cells seen, {r['heldout_views_in_cells_without_training']} of "
                      f"{r['heldout_views']} held-out views in cells with no training view", flush=True)
        path = ctx.stage_dir / "density.json"
        path.write_text(json.dumps(jsonable(out), indent=1), encoding="utf-8")
        return {"density": path.relative_to(ctx.root).as_posix()}
    return Stage("density", fn, "training views per cluster (k = 64 and the chosen k) and per direction cell")


def score_stage() -> Stage:
    def fn(ctx: Context):
        p = fit_params(ctx)
        cells: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for mesh in MESHES:
            data = load_mesh(mesh, int(ctx.p["stride"]))
            cells[mesh] = {}
            for split in SPLITS:
                train, held = split_masks(data["poses"], split)
                cells[mesh][split] = {}
                for seed in SEEDS:
                    res = Q.evaluate(data["keys"], data["costs"], data["direction_ids"], data["poses"].shells, train,
                                     held, seed, **p)
                    rows, model = res.pop("rows"), res.pop("model")
                    groups = rows["directions"]
                    draws = K.split_bootstrap_draws(len(np.unique(groups)), int(ctx.p["resamples"]),
                                                    int(CFG["bootstrap_seed"]))
                    res["ci"] = {}
                    for arm in res["arms"]:
                        _, low, high = K.ratio_ci(rows[f"{arm}_cost"], rows["single_cost"], groups, draws,
                                                  float(CFG["ci_level"]))
                        res["ci"][arm] = {"low": low, "high": high}
                    D.write_grid_table(unit_file(ctx.stage_dir, mesh, split, seed, "__table.bin"), model["table"])
                    arrays = {key: np.asarray(value) for key, value in rows.items()}
                    if model["centres"] is not None:
                        arrays.update(centres=model["centres"], columns=model["columns"], radii=model["radii"])
                    np.savez(unit_file(ctx.stage_dir, mesh, split, seed, "__rows.npz"), **arrays)
                    cells[mesh][split][str(seed)] = res
                    value = res["arms"]["table"]["vs_single"]
                    if math.isfinite(value):
                        ctx.metrics[f"table_vs_single_{mesh}_{split}_seed{seed}"] = round(float(value), 6)
                    ctx.metrics[f"share_cluster_{mesh}_{split}_seed{seed}"] = round(res["arms"]["table"]["shares"]["cluster"], 4)
                worst = Q.worst_of([cells[mesh][split][str(s)]["arms"]["table"]["vs_single"] for s in SEEDS])
                if math.isfinite(worst):
                    ctx.metrics[f"table_vs_single_worst_{mesh}_{split}"] = round(worst, 6)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(jsonable({"columns": list(COLUMNS), "cells": cells}), indent=1), encoding="utf-8")
        return {"scores": path.relative_to(ctx.root).as_posix(), "score_dir": ctx.stage_dir.relative_to(ctx.root).as_posix()}
    return Stage("score", fn, "per mesh, split, seed: k from the density, Hamerly fit, abstain, table; held-out views, CI")


def timing_stage() -> Stage:
    """The lookup, timed natively and counted beside the gate. One unit per mesh and split, at the timing seed. The
    tool is idea 141's; this flow builds nothing. A missing tool is INCOMPLETE, never a guessed time."""
    def fn(ctx: Context):
        exe = D.tool_path(fc.REPO)
        if not exe.is_file():
            raise Incomplete(f"{D.TOOL_REL} is not built (playground/141_selection_calibrated_fallback/cpp/build_tool.bat); "
                             "the lookup is not timed, so nothing is counted beside the gate")
        check_pins()
        seed = int(TIMING["seed"])
        prices = D.unit_prices(TIMING_VERDICT, COLUMNS, TIMING["key_format"], TIMING["alias"])
        score_dir = ctx.root / ctx.out["score_dir"]
        out: Dict[str, Dict[str, Any]] = {}
        for mesh in MESHES:
            data = load_mesh(mesh, int(ctx.p["stride"]))
            out[mesh] = {}
            for split in SPLITS:
                rows = np.load(unit_file(score_dir, mesh, split, seed, "__rows.npz"))
                held = rows["heldout"]
                single = int(rows["single_column"])
                table_path = unit_file(score_dir, mesh, split, seed, "__table.bin")
                prefix = unit_file(ctx.stage_dir, mesh, split, seed, "")
                poses_path = Path(f"{prefix}__poses.f32")
                count = D.write_poses_f32(poses_path, data["keys"][held, :3], data["keys"][held, 3])
                has_centres = "centres" in rows.files
                knn = D.write_knn_files(Path(f"{prefix}__centres"), rows["centres"], rows["columns"]) if has_centres else None
                arms = timing_arms(has_centres)
                fc.run(D.timing_command(exe, poses=poses_path, rows=count, arms=arms, out_prefix=prefix, knn=knn,
                                        table=table_path, fallback=single, warmup=int(TIMING["warmup"]),
                                        repeats=int(ctx.p["timing_repeats"]), inner=int(TIMING["inner"]),
                                        order_seed=int(TIMING["order_seed"])), log=Path(f"{prefix}__tool.log"))
                summary = D.read_summary(Path(f"{prefix}_summary.csv"))
                table = D.read_grid_table(table_path)
                want, _ = D.lookup(table, *D.poses_from_f32(poses_path), single)
                got = D.read_answers(prefix, "table", count)
                if not np.array_equal(got, want):
                    raise fc.StepFailed(f"{mesh} {split}: the tool's table answers differ from the Python lookup on "
                                        f"{int((got != want).sum())} of {count} views; the timed code is not the scored policy")
                entry: Dict[str, Any] = {
                    "seed": seed, "views": count,
                    "ns_per_view": {name: float(summary[name]["median_ns_per_view"]) for name, _ in arms},
                    "float32_pick_differs": int((want != rows["table_pick"]).sum()),
                    "counted": None}
                if mesh == TIMING["priced_mesh"] and prices is not None:
                    floor = entry["ns_per_view"]["single"]
                    counted = {"table": D.counted_ratio(rows["table_cost"], rows["table_pick"], rows["single_cost"], single,
                                                        prices, entry["ns_per_view"]["table"], floor)}
                    if has_centres:
                        counted["centre_loop"] = D.counted_ratio(rows["exact_cost"], rows["exact_pick"], rows["single_cost"],
                                                                 single, prices, entry["ns_per_view"]["centre_loop"], floor)
                    entry["counted"] = counted
                    ctx.metrics[f"counted_ratio_table_{mesh}_{split}"] = round(counted["table"]["counted_ratio"], 6)
                ctx.metrics[f"lookup_ns_{mesh}_{split}"] = round(entry["ns_per_view"]["table"], 2)
                out[mesh][split] = entry
        path = ctx.stage_dir / "timing.json"
        path.write_text(json.dumps(jsonable(out), indent=1), encoding="utf-8")
        return {"timing": path.relative_to(ctx.root).as_posix()}
    return Stage("timing", fn, "idea 141's tool: table lookup vs nearest-centre loop, ns per view; counted ratio on the bunny")


def summary_lines(mode: str, cells: Dict[str, Any], headroom: Dict[str, Any], density: Dict[str, Any],
                  timing: Dict[str, Any], rows: Sequence[Dict[str, Any]], original: Sequence[Dict[str, Any]],
                  k_reference: int) -> List[str]:
    lines = [f"# {IDEA.name} - gate summary ({mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
             "Gated row per mesh: the worst of the k-means seeds on each split, for the table pick. A mesh with "
             "headroom must win on the seen directions (interleaved: ratio < 1 and CI upper < 1) and do no harm on "
             "the unseen ones (cap_holdout: ratio <= 1.0; the cap has no training view by design, so an abstaining "
             "view takes the best single). A mesh without headroom must do no harm on both.", "",
             "| mesh | rule | worst seen ratio (interleaved) | worst seen CI upper | worst unseen ratio (cap_holdout) | row ok |",
             "|---|---|---:|---:|---:|---|"]
    for r in rows:
        lines.append(f"| {r['unit']} | {r['rule']} | {fmt(r['seen_ratio'])} | {fmt(r['seen_ci_high'])} | "
                     f"{fmt(r['unseen_ratio'])} | {'pass' if GATE_SPEC.unit_passes(r) else 'fail'} |")
    passed = sum(1 for r in original if original_passes(r))
    lines += ["", f"## Original gate ({NOT_VERDICT})", "", f"> {ORIGINAL_GATE}", "",
              f"Would pass {passed}/{len(original)} meshes. Reported only: where the abstain rule sends every cap view "
              "to the best single, the ratio is exactly 1 and its strict `< 1` fails by construction.", "",
              "| mesh | worst table pick / best single (cap_holdout) | worst CI upper | reading |", "|---|---:|---:|---|"]
    for row in original:
        lines.append(f"| {row['unit']} | {fmt(row['ratio_vs_best_single'])} | {fmt(row['ratio_vs_best_single_ci_upper'])} | "
                     f"{'pass' if original_passes(row) else 'fail'} |")
    lines += ["", "## Headroom (measured first)", "",
              f"Per-view ceiling / best single. A unit whose training headroom is under {CFG['min_headroom']} is marked "
              "`no headroom`: no pick can win there, and it is reported, not hidden.", "",
              "| mesh | split | best single | ceiling / single, training views | ceiling / single, held-out views | mark |",
              "|---|---|---|---:|---:|---|"]
    for mesh in MESHES:
        for split in SPLITS:
            h = headroom[mesh][split]
            lines.append(f"| {mesh} | {split} | `{h['best_single']}` | {fmt(h['train']['ceiling_vs_single'])} | "
                         f"{fmt(h['heldout']['ceiling_vs_single'])} | {'no headroom' if h['train']['no_headroom'] else ''} |")
    lines += ["", "## Data density (measured first)", "",
              "| mesh | split | training views | cells with training views | training views per seen cell min / median / max | "
              "held-out views | held-out views in cells with no training view |", "|---|---|---:|---:|---|---:|---:|"]
    for mesh in MESHES:
        for split in SPLITS:
            d = density[mesh][split]
            r = d["regions"]
            lines.append(f"| {mesh} | {split} | {d['train_views']} | {r['cells_with_training_views']} of {r['cells_total']} | "
                         f"{r['train_views_per_cell_min']} / {r['train_views_per_cell_median']:.1f} / "
                         f"{r['train_views_per_cell_max']} | {r['heldout_views']} | {r['heldout_views_in_cells_without_training']} |")
    lines += ["", f"Training views per cluster, for idea 71's k = {k_reference} and for the k chosen from the density "
              f"(largest candidate with at least the configured views in every cluster):", "",
              f"| mesh | split | seed | k = {k_reference}: min / median / mean / max (empty) | chosen k | "
              "chosen k: min / median / mean / max | distances skipped by Hamerly |", "|---|---|---:|---|---:|---|---:|"]

    def dens(d: Optional[Dict[str, Any]]) -> str:
        if d is None:
            return "n/a"
        return f"{d['views_min']} / {d['views_median']:.1f} / {d['views_mean']:.1f} / {d['views_max']} ({d['empty_clusters']})"

    for mesh in MESHES:
        for split in SPLITS:
            for seed in SEEDS:
                s = density[mesh][split]["seeds"][str(seed)]
                c = cells[mesh][split][str(seed)]
                skipped = "n/a" if c["hamerly"] is None else f"{c['hamerly']['skipped_share']:.3f}"
                chosen = "none (density not met: best single everywhere)" if s["k"] is None else str(s["k"])
                lines.append(f"| {mesh} | {split} | {seed} | {dens(s['reference'])} | {chosen} | {dens(s['chosen'])} | {skipped} |")
    lines += ["", "## Per split, seed (reported)", "",
              "table = the shipped lookup (gated). exact = nearest centre per view with the same abstain "
              f"rule. kmeans71 = idea 71's arm (k = {k_reference}, no abstain). Shares are of the held-out views.", "",
              "| mesh | split | seed | table / best single [95 % CI] | exact / best single | kmeans71 / best single | "
              "per-view ceiling / best single | share served by a cluster | share sent to the best single | "
              "abstain share in unseen cells | abstain share in seen cells | table = exact on | table / default SAH |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for mesh in MESHES:
        for split in SPLITS:
            for seed in SEEDS:
                c = cells[mesh][split][str(seed)]
                t = c["arms"]["table"]
                ref = c["arms"].get("kmeans71")
                lines.append(
                    f"| {mesh} | {split} | {seed} | {fmt(t['vs_single'])} [{fmt(c['ci']['table']['low'])}, "
                    f"{fmt(c['ci']['table']['high'])}] | {fmt(c['arms']['exact']['vs_single'])} | "
                    f"{fmt(None if ref is None else ref['vs_single'])} | {fmt(c['ceiling_vs_single'])} | "
                    f"{t['shares']['cluster']:.4f} | {t['shares']['single']:.4f} | {fmt(t['abstain_share_in_unseen_cells'], 4)} | "
                    f"{fmt(t['abstain_share_in_seen_cells'], 4)} | {c['table_exact_agreement']:.4f} | {fmt(t['vs_sah'])} |")
    lines += ["", "## Lookup timed and counted (reported beside the gate)", "",
              "Median ns per view from idea 141's tool (`nosp_x141_decision_timing`), on the held-out views, at seed "
              f"{TIMING['seed']}. `centre loop` is the nearest-centre distance loop the table replaces (knn:1 over the "
              "centres; it has no abstain test, so it is a lower bound of the exact arm's decision). The counted ratio "
              "is (walk + decision) / (best single's walk + the constant arm's time), with each view's counted cost "
              "priced at its structure's recorded time per unit (idea 55, bunny only; the default SAH priced as "
              "flatbvh-sah).", "",
              "| mesh | split | table lookup ns | centre loop ns | constant ns | walk ratio (time-priced) | "
              "counted ratio, table | decision share of the frame | counted ratio, centre loop | float32 picks that differ |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for mesh in MESHES:
        for split in SPLITS:
            t = timing[mesh][split]
            ns = t["ns_per_view"]
            loop = fmt(ns.get("centre_loop"), 1)
            if t["counted"] is None:
                tail = "not timed: no recorded time per unit | n/a | n/a | n/a"
            else:
                ct = t["counted"]["table"]
                cl = t["counted"].get("centre_loop")
                tail = (f"{fmt(ct['walk_ratio'])} | {fmt(ct['counted_ratio'])} | {fmt(ct['decision_share'], 6)} | "
                        f"{fmt(None if cl is None else cl['counted_ratio'])}")
            lines.append(f"| {mesh} | {split} | {fmt(ns['table'], 1)} | {loop} | {fmt(ns['single'], 1)} | {tail} | "
                         f"{t['float32_pick_differs']} |")
    lines += ["", "## What this does not say", "",
              "- The memory of the eight structures and their one-time builds are **not counted**. The table itself is "
              f"{D.FACES * int(CFG['table_cells_per_side']) ** 2 * SHELL_COUNT} int32 entries.",
              "- Costs are counted composites from idea 65's recorded per-view costs, not timed. Only the bunny has a "
              "time-priced reading; the dragons' lookup time is measured but their walk is not priced.",
              "- The per-view ceiling is found by trying every column on the same views. No pick can beat it.",
              "- The baseline is the best single column, chosen on the training views; it is one of the table's own answers.",
              "- k, the abstain factor and the table size are fixed in the config before any run and never tuned on "
              "held-out views.", ""]
    return lines


def summary_stage() -> Stage:
    def fn(ctx: Context):
        cells = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))["cells"]
        headroom = json.loads((ctx.root / ctx.out["headroom"]).read_text(encoding="utf-8"))
        density = json.loads((ctx.root / ctx.out["density"]).read_text(encoding="utf-8"))
        timing = json.loads((ctx.root / ctx.out["timing"]).read_text(encoding="utf-8"))
        rows = gate_rows(cells, headroom)
        result = GATE_SPEC.evaluate(rows, expected=len(MESHES))
        original = original_rows(cells)
        ctx.metrics["original_gate_would_pass"] = float(sum(1 for r in original if original_passes(r)))
        lines = summary_lines(ctx.mode, cells, headroom, density, timing, rows, original, int(ctx.p["k_reference"]))
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec); idea 71's original gate reading beside it")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(config=CFG, shells=CFG["shells"]),
        full=dict(stride=1, resamples=int(CFG["bootstrap_resamples"]), k_candidates=list(CFG["k_candidates"]),
                  k_reference=int(CFG["k_reference"]), min_views_per_cluster=int(CFG["min_views_per_cluster"]),
                  timing_repeats=int(TIMING["repeats"])),
        # Quick: every 5th direction, small k, 200 resamples. Wiring only, never a verdict.
        quick=dict(stride=int(CFG["quick_stride"]), resamples=int(CFG["quick_bootstrap_resamples"]),
                   k_candidates=list(CFG["quick_k_candidates"]), k_reference=int(CFG["quick_k_reference"]),
                   min_views_per_cluster=int(CFG["quick_min_views_per_cluster"]), timing_repeats=3),
    ),
    stages=[inputs_stage(), headroom_stage(), density_stage(), score_stage(), timing_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
