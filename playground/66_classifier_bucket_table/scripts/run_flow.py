"""
Idea 66 - a direction table that picks a candidate per cell from the classifier's picks (ideas 56 + 65), on the pipeline engine.
Plan: .ignore/implementation/plan_merge_ideas_66_70.md, section 66.

Idea 56's classifier picks one plane per view. Idea 65's table keys its choice on the view's direction cell. This flow
trains idea 56's classifier (idea 51's trainer, unchanged) on the training views of each split, takes its picks on the
training views only, and fills a 96-cell table from them: each cell keeps the pick with the largest total SAH cost over
the training views of that cell that picked it. A held-out view looks up its cell. Per mesh x split x seed, scored by
nosp_pred_eval root mode on the same views and rays:

    table       the cell's candidate on a held-out view (the gate's arm, per seed)
    classifier  the classifier's own pick on each held-out view (reported)
    constant    the best constant cell on the training views (reported)
    SAH         traced by the tool on every view (the gate's baseline)

The gate reads cap_holdout: directions above y = 0.7, none of them in training. Interleaved is reported only.
No parity stage and no replay: the tool traces every arm, and the SAH column must agree across arms.

Bunny: idea 56's v1080 dataset. Dragons: v1000 datasets from the same cache, built with --mesh (sha256 checked).

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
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
# Appended, not inserted: those folders hold a run_flow.py of their own, which must never shadow this one.
for _other in ("51_cost_model_distillation", "56_classifier_vs_sah", "65_structure_bucket_table"):
    _path = _playground / _other / "scripts"
    if str(_path) not in sys.path:
        sys.path.append(str(_path))

import classifier_core as K  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import rank_candidates as R  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_surrogate as T  # type: ignore # noqa: E402
import classifier_table_core as CT  # noqa: E402
from dataset_preprocessor import (NormalizationStats, compute_norm_stats, compute_unit_directions,  # type: ignore # noqa: E402
                                  encode_pose_direction_logdist_rot6d, make_splits, read_dataset)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "table_classifier.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
GATE_SPLIT: str = CFG["gate_split"]
REPORTED_SPLITS: Tuple[str, ...] = tuple(CFG["reported_splits"])
SPLITS: Tuple[str, ...] = (GATE_SPLIT, *REPORTED_SPLITS)
SEEDS_KEY = "seeds"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # the repository's frozen cost weights

GATE = ("for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out unseen "
        "directions (cap_holdout), pooled table cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, "
        "resampling whole directions, < 1")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", CFG["gate_max_ratio"]),
              Criterion("ratio_vs_sah_ci_upper", "<", CFG["gate_max_ci_upper"])),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3)",
    min_units=len(MESHES), model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # a rejected pick is scored as the SAH tree, so SAH is among the table's outcomes
    baseline="SAH, traced by nosp_pred_eval on the same held-out views and rays; best constant cell and the classifier's "
             "own per-view picks reported beside it",
    notes="pooled nosp_pred_eval pred_cost / sah_cost_rebuilt over the cap_holdout held-out views, worst of 3 training seeds "
          "per mesh; interleaved reported, not gated. Gate fixed in .ignore/implementation/plan_merge_ideas_66_70.md, section 66, "
          "before any run")

DECLARED = "Gate fixed in .ignore/implementation/plan_merge_ideas_66_70.md, section 66, before any run"

# What this flow runs of idea 51 and 56. import_scan does not follow another idea's folder, so nothing else
# ties a verdict here to these bytes. A change there refuses the run until this table is updated.
IDEA51_PINS = {"rank_candidates.py": "b8943376de5477caeabf018d3302e6c566dc73656afafcc12343ddf18b1be783",
               "train_surrogate.py": "dbd7fc84ff2f5ab4b33efd965fa67e4f4bd1665b06f48f6fb18cb6b9794ab011"}
_idea51_scripts = _playground / "51_cost_model_distillation" / "scripts"


def pin_problems(folder: Path = _idea51_scripts) -> List[str]:
    return [name for name, sha in IDEA51_PINS.items()
            if hashlib.sha256((folder / name).read_bytes()).hexdigest() != sha]


# -- helpers --------------------------------------------------------------------------

def unit_name(mesh: str, split: str, seed: object) -> str:
    return f"{mesh}/{split}/{seed}"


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


def _load(ctx: Context, mesh: str):
    _, records = read_dataset(Path(ctx.out["datasets"][mesh]))
    if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(len(records))).all():
        raise fc.StepFailed(f"{mesh}: the dataset's view ids are not its row numbers; the candidates would go to the wrong views")
    costs = np.asarray(records["costVector"], np.float64)
    sah = np.asarray(records["sahCost"], np.float64)
    if costs.shape[1] != R.CANDIDATE_COUNT:
        raise fc.StepFailed(f"{mesh}: the cost vector has {costs.shape[1]} cells, this flow's candidates are {R.CANDIDATE_COUNT}")
    return records, costs, sah


def _directions(records: np.ndarray) -> np.ndarray:
    """Unit direction of each view from the scene centre. Geometry only: nothing here reads a cost."""
    return compute_unit_directions(records, compute_norm_stats(records))


def _encoded(records: np.ndarray, stats_path: Path) -> np.ndarray:
    return encode_pose_direction_logdist_rot6d(records, NormalizationStats.load(stats_path))


def _require_runtime() -> None:
    try:
        import onnx  # noqa: F401
        import onnxruntime  # noqa: F401
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")
    if T.torch is None:
        raise Incomplete("torch could not be imported by idea 51's trainer; nothing to train")


def _root_rows(views: Sequence[int], candidates: Sequence[int]) -> List[List[float]]:
    return [R.root_row(v, c) for v, c in zip(views, candidates)]


def _score(ctx: Context, mesh: str, name: str, rows: Sequence[Sequence[float]],
           fingerprint: Optional[Tuple[str, str]]) -> Tuple[Dict, Optional[Dict]]:
    """Root rows -> nosp_pred_eval -> {view: its measured row}. The tool's own eta gate decides nothing here.
    `fingerprint` is (path, sha256) of what chose the rows; None for a baseline."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    ds = Path(ctx.out["datasets"][mesh])
    sha = po.sha256_file(ds)
    pred = ctx.stage_dir / f"{name}.csv"
    path, model_sha = fingerprint if fingerprint else ("none", f"baseline:{name}")
    prov = po.write_predictions_csv(pred, "root", rows, onnx=Path(path), model_sha256=model_sha, train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", str(ds), "--predictions", pred, "--out", prefix, "--split-name", name, *mesh_args(mesh)],
                  log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = {int(r["view_id"]): {"cost": float(r["pred_cost"]), "sah": float(r["sah_cost_rebuilt"]),
                                     "degenerate": int(r["degenerate"])}
                 for r in csv.DictReader(f)}
    return views, (prov.__dict__ if fingerprint else None)


def _same_views(got: Mapping[int, object], views: Sequence[int], name: str) -> None:
    if set(got) != {int(v) for v in views}:
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ {int(v) for v in views})[:8]}")


def _same_sah(got: Mapping[int, Mapping[str, float]], reference: Mapping[int, Mapping[str, float]], name: str) -> None:
    for view, row in got.items():
        if row["sah"] != reference[view]["sah"]:
            raise fc.StepFailed(f"{name} view {view}: SAH {row['sah']} but {reference[view]['sah']} for the baseline: "
                                "the arms did not trace the same rays")


def _column(views: Mapping[str, Mapping[str, float]], order: Sequence[int], key: str) -> np.ndarray:
    return np.array([float(views[str(v)][key]) for v in order], np.float64)


# -- stages -----------------------------------------------------------------------------

def _check_lattice_is_new(ctx: Context, records: np.ndarray, heldout: np.ndarray) -> None:
    """Idea 51's directions, from the tool that made them. Bunny only: the dragons are new meshes, not idea 51's.
    Geometry only: nothing here reads a cost."""
    exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
    count = int(CFG["idea51_views"])
    dump = ctx.stage_dir / "idea51_poses.csv"
    fc.run([exe, "--dump-poses", dump, "--views", str(count), "--radius-scales", ctx.p["shells"],
            "--seed", str(ctx.p["datagen_seed"])], log=ctx.stage_dir / "dump_idea51_poses.log")
    gate_directions = compute_unit_directions(records[heldout], compute_norm_stats(records))
    angles = K.nearest_angles_deg(gate_directions, K.read_dump_directions(dump, count))
    ctx.metrics["gate_direction_min_angle_to_idea51_deg"] = round(float(angles.min()), 3)
    ctx.metrics["gate_direction_median_angle_to_idea51_deg"] = round(float(np.median(angles)), 3)
    limit = float(CFG["min_angle_from_idea51_deg"])
    if ctx.mode == "full" and angles.min() < limit:
        raise fc.StepFailed(f"a gate direction is {angles.min():.3f} degrees from one of idea 51's, under {limit}: "
                            "these are not new views, so the run would replay a known number")


def dataset() -> Stage:
    """Bunny v1080 (idea 56's cache tag) and the two dragons v1000, from the shared cache. Dragons carry --mesh."""
    def fn(ctx: Context):
        out: Dict[str, str] = {}
        for mesh in MESHES:
            views = int(ctx.p["views"][mesh])
            shells = ctx.p["shells"]
            rays = int(ctx.p["rays"])
            tag = f"{mesh}_v{views}_r{rays}_seed{ctx.p['datagen_seed']}_shells{shells.replace(',', '-')}"
            path = fc.ensure_dataset(S.CACHE / f"{tag}.nospds", views=views, radius_scales=shells, rays=rays,
                                     seed=int(ctx.p["datagen_seed"]),
                                     existing=ctx.dataset_override if mesh == "bunny" else None,
                                     log_dir=ctx.stage_dir, extra_args=mesh_args(mesh))
            out[mesh] = str(path)
        return {"datasets": out}
    return Stage("dataset", fn, "bunny v1080 and dragon v1000 datasets (shared cache, dragons with --mesh)")


def prepare() -> Stage:
    """Per mesh and split: the training and held-out views, the pose normalization from training views, and the best
    constant cell from training views. Validation rows make_splits returns are never read."""
    def fn(ctx: Context):
        changed = pin_problems()
        if changed:
            raise fc.StepFailed(f"idea 51's {changed} no longer match IDEA51_PINS: this would not be the arm it reported")
        splits: Dict[str, Dict[str, Dict]] = {}
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
            if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
                raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                    f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
            views = int(ctx.p["views"][mesh])
            records, costs, sah = _load(ctx, mesh)
            want = views * len(ctx.p["shells"].split(","))
            if int(prov["orbit_view_count"]) != views or len(records) != want:
                raise fc.StepFailed(f"{ds.name} has {prov['orbit_view_count']} directions and {len(records)} views; "
                                    f"this flow needs {views} and {want}")
            splits[mesh] = {}
            for split in SPLITS:
                parts = make_splits(records, split, stats=compute_norm_stats(records))
                train_rows, heldout = np.asarray(parts.train, np.int64), np.asarray(parts.test, np.int64)
                if not len(train_rows) or not len(heldout):
                    raise fc.StepFailed(f"{mesh} {split}: {len(train_rows)} training and {len(heldout)} held-out views")
                shared = K.shared_directions(train_rows, heldout, views)
                if shared:
                    raise fc.StepFailed(f"{mesh} {split}: {len(shared)} held-out directions are also in training, "
                                        f"e.g. {shared[:8]}: these are not unseen directions")
                stats = ctx.stage_dir / f"{mesh}_norm_stats_{split}.json"
                compute_norm_stats(records[train_rows]).save(stats)
                constant = T.best_constant(costs[train_rows], sah[train_rows])
                splits[mesh][split] = {"train": train_rows.tolist(), "heldout": heldout.tolist(),
                                       "stats": str(stats), "constant": int(constant)}
                ctx.metrics[f"heldout_views_{mesh}_{split}"] = float(len(heldout))
                ctx.metrics[f"constant_cell_{mesh}_{split}"] = float(constant)
            if mesh == "bunny":
                _check_lattice_is_new(ctx, records, np.asarray(splits[mesh][GATE_SPLIT]["heldout"], np.int64))
        return {"splits": splits}
    return Stage("prepare", fn, "splits, pose normalization and best constant from training views; refuses seen directions")


def train() -> Stage:
    def fn(ctx: Context):
        _require_runtime()
        models: Dict[str, str] = {}
        for mesh in MESHES:
            records, costs, _ = _load(ctx, mesh)
            for split in SPLITS:
                info = ctx.out["splits"][mesh][split]
                encoded = _encoded(records, Path(info["stats"]))
                rows = np.asarray(info["train"], np.int64)
                for seed in ctx.p[SEEDS_KEY]:
                    unit = unit_name(mesh, split, seed)
                    got = T.train_classifier(encoded, costs, rows, seed=int(seed), epochs=int(ctx.p["epochs"]), cfg=CFG,
                                             out_dir=ctx.stage_dir / mesh / split / f"seed{seed}",
                                             dataset=Path(ctx.out["datasets"][mesh]))
                    print(f"{unit}: classifier loss {got['first_loss']:.4f} -> {got['final_loss']:.4f}", flush=True)
                    models[unit] = got["onnx"]
                    ctx.metrics[f"parameters_classifier_{mesh}"] = float(got["parameters"])
        return {"models": models}
    return Stage("train", fn, "idea 51's classifier per mesh x split x seed, on the training views")


def picks() -> Stage:
    """The deployed graph's candidate ids, on the training views (to fit the table) and the held-out views."""
    def fn(ctx: Context):
        _require_runtime()
        chosen: Dict[str, Dict[str, List[int]]] = {}
        for mesh in MESHES:
            records, _, _ = _load(ctx, mesh)
            sha = po.sha256_file(Path(ctx.out["datasets"][mesh]))
            for split in SPLITS:
                info = ctx.out["splits"][mesh][split]
                encoded = _encoded(records, Path(info["stats"]))
                for seed in ctx.p[SEEDS_KEY]:
                    unit = unit_name(mesh, split, seed)
                    graph = Path(ctx.out["models"][unit])
                    if po.train_dataset_sha(graph) != sha:
                        raise fc.StepFailed(f"{graph} is not bound to {ctx.out['datasets'][mesh]}")
                    classifier = R.open_classifier(graph)
                    chosen[unit] = {"train": [R.pick_direct(encoded[v], classifier) for v in info["train"]],
                                    "heldout": [R.pick_direct(encoded[v], classifier) for v in info["heldout"]]}
        path = ctx.stage_dir / "picks.json"
        path.write_text(json.dumps(chosen), encoding="utf-8")
        return {"picks": str(path)}
    return Stage("picks", fn, "the classifier's candidate ids on the training and held-out views")


def tables() -> Stage:
    """The 96-cell table of each unit, fitted on its training views only, and its held-out candidates."""
    def fn(ctx: Context):
        chosen = json.loads(Path(ctx.out["picks"]).read_text(encoding="utf-8"))
        per_side = int(CFG["cells_per_side"])
        out: Dict[str, Dict] = {}
        for mesh in MESHES:
            records, _, sah = _load(ctx, mesh)
            dirs = _directions(records)
            for split in SPLITS:
                info = ctx.out["splits"][mesh][split]
                train = np.asarray(info["train"], np.int64)
                held = np.asarray(info["heldout"], np.int64)
                for seed in ctx.p[SEEDS_KEY]:
                    unit = unit_name(mesh, split, seed)
                    table = CT.fit_cell_candidates(CT.cell_of(dirs[train], per_side),
                                                   np.asarray(chosen[unit]["train"], np.int64), sah[train], per_side)
                    held_pick = CT.apply_cell_candidates(table, CT.cell_of(dirs[held], per_side))
                    out[unit] = {"candidate_of_cell": table.candidate_of_cell.tolist(), "empty_cells": table.empty_cells,
                                 "heldout": held_pick.tolist()}
                    ctx.metrics[f"empty_cells_{mesh}_{split}_seed{seed}"] = float(table.empty_cells)
        path = ctx.stage_dir / "tables.json"
        path.write_text(json.dumps(out), encoding="utf-8")
        return {"tables": str(path)}
    return Stage("tables", fn, "96-cell table per unit, fitted on training picks only; held-out views look up their cell")


def score() -> Stage:
    """Table, classifier and constant on the same held-out views and rays. Every arm must trace the same SAH tree."""
    def fn(ctx: Context):
        tables_path = Path(ctx.out["tables"])
        tables_sha = po.sha256_file(tables_path)
        tables_data = json.loads(tables_path.read_text(encoding="utf-8"))
        chosen = json.loads(Path(ctx.out["picks"]).read_text(encoding="utf-8"))
        arms: Dict[str, Dict] = {}
        provenance: List[Dict] = []
        for mesh in MESHES:
            for split in SPLITS:
                info = ctx.out["splits"][mesh][split]
                heldout = info["heldout"]
                tag = f"{mesh}_{split}"
                constant_rows = _root_rows(heldout, [info["constant"]] * len(heldout))
                reference, _ = _score(ctx, mesh, f"{tag}_constant", constant_rows, None)
                _same_views(reference, heldout, f"{tag} constant")
                arms[f"{mesh}/{split}/constant"] = {"views": {str(v): row for v, row in reference.items()}}
                for seed in ctx.p[SEEDS_KEY]:
                    unit = unit_name(mesh, split, seed)
                    name = f"{tag}_seed{seed}_table"
                    views, prov = _score(ctx, mesh, name, _root_rows(heldout, tables_data[unit]["heldout"]),
                                         (str(tables_path), tables_sha))
                    _same_views(views, heldout, name)
                    _same_sah(views, reference, name)
                    provenance.append(prov)
                    arms[f"{unit}/table"] = {"views": {str(v): row for v, row in views.items()}}
                    graph = ctx.out["models"][unit]
                    name = f"{tag}_seed{seed}_classifier"
                    views, prov = _score(ctx, mesh, name, _root_rows(heldout, chosen[unit]["heldout"]),
                                         (graph, po.sha256_file(Path(graph))))
                    _same_views(views, heldout, name)
                    _same_sah(views, reference, name)
                    provenance.append(prov)
                    arms[f"{unit}/classifier"] = {"views": {str(v): row for v, row in views.items()}}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(arms), encoding="utf-8")
        return {"arms": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "table, classifier and constant: nosp_pred_eval root mode on the same views and rays")


def _measure(arms: Mapping[str, Mapping], mesh: str, split: str, seeds: Sequence[Any], directions: int, *,
             resamples: int, draw_seed: int, level: float) -> Dict[str, Any]:
    """Every ratio of one mesh and split, from the measured rows in arms.json. Nothing here chooses anything."""
    base = arms[f"{mesh}/{split}/constant"]["views"]
    order = sorted(int(v) for v in base)
    views = np.array(order, np.int64)
    dirs = K.direction_ids(views, directions)
    sah = _column(base, order, "sah")
    constant = _column(base, order, "cost")
    draws = K.split_bootstrap_draws(len(np.unique(dirs)), resamples, draw_seed)
    measured: Dict[str, Any] = {"views": len(order), "directions": int(len(np.unique(dirs))),
                                "constant_vs_sah": K.ratio_ci(constant, sah, dirs, draws, level), "seeds": {}}
    for one in seeds:
        table_rows = arms[f"{unit_name(mesh, split, one)}/table"]["views"]
        classifier_rows = arms[f"{unit_name(mesh, split, one)}/classifier"]["views"]
        measured["seeds"][str(one)] = {
            "table": {"vs_sah": K.ratio_ci(_column(table_rows, order, "cost"), sah, dirs, draws, level),
                      "rejected_picks": int(sum(float(table_rows[str(v)]["degenerate"]) > 0 for v in order))},
            "classifier": {"vs_sah": K.ratio_ci(_column(classifier_rows, order, "cost"), sah, dirs, draws, level)}}
    return measured


def summary() -> Stage:
    def fn(ctx: Context):
        arms = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        seeds = list(ctx.p[SEEDS_KEY])
        resamples = int(ctx.p["resamples"])
        measured = {mesh: {split: _measure(arms, mesh, split, seeds, int(ctx.p["views"][mesh]), resamples=resamples,
                                           draw_seed=int(CFG["bootstrap_seed"]), level=float(CFG["ci_level"]))
                           for split in SPLITS}
                    for mesh in MESHES}
        rows = []
        for mesh in MESHES:
            cap = measured[mesh][GATE_SPLIT]["seeds"]
            worst = float(np.max([cap[str(s)]["table"]["vs_sah"][0] for s in seeds]))
            worst_upper = float(np.max([cap[str(s)]["table"]["vs_sah"][2] for s in seeds]))
            rows.append({"unit": mesh, "ratio_vs_sah": worst, "ratio_vs_sah_ci_upper": worst_upper})
            ctx.metrics[f"table_vs_sah_worst_{mesh}_{GATE_SPLIT}"] = round(worst, 6)
            ctx.metrics[f"table_vs_sah_ci_upper_worst_{mesh}_{GATE_SPLIT}"] = round(worst_upper, 6)
            for split in SPLITS:
                for s in seeds:
                    got = measured[mesh][split]["seeds"][str(s)]
                    ctx.metrics[f"table_vs_sah_{mesh}_{split}_seed{s}"] = round(got["table"]["vs_sah"][0], 6)
                    ctx.metrics[f"classifier_vs_sah_{mesh}_{split}_seed{s}"] = round(got["classifier"]["vs_sah"][0], 6)
        result = GATE_SPEC.evaluate(rows, expected=len(MESHES))
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"gate: {GATE}", "", f"{DECLARED}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} meshes pass**", "",
                 f"## Gated: {GATE_SPLIT}, unseen directions outside the training region", "",
                 "| mesh | worst seed table / SAH [95 % CI] | worst seed CI upper | gate |", "|---|---:|---:|---|"]
        for row in rows:
            ok = "pass" if row["ratio_vs_sah"] < CFG["gate_max_ratio"] and row["ratio_vs_sah_ci_upper"] < CFG["gate_max_ci_upper"] else "fail"
            lines.append(f"| {row['unit']} | {row['ratio_vs_sah']:.5f} | {row['ratio_vs_sah_ci_upper']:.5f} | {ok} |")
        lines += ["", "## Per split and seed. cap_holdout is gated; interleaved is reported, not gated", "",
                  "| mesh | split | seed | table / SAH [95 % CI] | classifier / SAH | constant / SAH | views | directions | rejected table picks |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for mesh in MESHES:
            for split in SPLITS:
                cell = measured[mesh][split]
                for s in seeds:
                    got = cell["seeds"][str(s)]
                    lo, hi = got["table"]["vs_sah"][1], got["table"]["vs_sah"][2]
                    lines.append(f"| {mesh} | {split} | {s} | {got['table']['vs_sah'][0]:.5f} [{lo:.5f}, {hi:.5f}] | "
                                 f"{got['classifier']['vs_sah'][0]:.5f} | {cell['constant_vs_sah'][0]:.5f} | {cell['views']} | "
                                 f"{cell['directions']} | {got['table']['rejected_picks']} |")
        lines += ["", "## What this does not show", "",
                  "- Cost is the frozen Ct * box + Ci * tri proxy, counted, not wall time. Inference of the classifier is not charged.",
                  "- A rejected pick costs the SAH tree's, as in idea 56.",
                  "- One trained classifier per seed, one held-out cap per mesh, fixed rays. The CI covers which directions were sampled.",
                  "- The table is fitted on the classifier's own picks, so it can differ from the classifier per view; both are reported.",
                  "- The constant cell is the table's own choice of baseline; SAH is reported beside it.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        worst_text = "; ".join("%s %.5f" % (r["unit"], r["ratio_vs_sah"]) for r in rows)
        note = "table / SAH worst seed per mesh: " + worst_text + "; " + DECLARED
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter so that editing it re-runs the flow.
        common=dict(shells=CFG["shells"], datagen_seed=CFG["datagen_seed"], seeds=list(CFG["seeds"]), config=CFG),
        full=dict(views=dict(CFG["views"]), rays=int(CFG["rays"]), epochs=int(CFG["epochs"]),
                  resamples=int(CFG["bootstrap_resamples"])),
        quick=dict(views={mesh: int(CFG["quick_views"]) for mesh in MESHES}, rays=int(CFG["quick_rays"]),
                   epochs=int(CFG["quick_epochs"]), resamples=int(CFG["quick_bootstrap_resamples"])),
    ),
    stages=[dataset(), prepare(), train(), picks(), tables(), score(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
