"""
Idea 69 - the onion cache over idea 56's classifier, on the shared pipeline engine.
Plan: .ignore/implementation/plan_merge_ideas_66_70.md (section 69, rules in section 0).

Idea 56 gated the classifier alone. This flow keeps that classifier and adds a cache in front of it. The
classifier's pick for each training view is stored by pose. A held-out view takes the pick of its nearest
cached views of other directions when they all agree and the farthest of them is within d_max (a hit). Otherwise
the classifier runs (a miss). d_max is fitted on an inner cap of training directions, never on held-out views.

Per mesh (bunny v1080; dragon_res4 and dragon_res3 v1000), per split and per seed (1337, 7, 42):

    datagen   nosp_datagen per mesh: the bunny is idea 56's cached dataset, the dragons use --mesh
    prepare   splits, pose normalization and best constant cell, from training views only
    train     idea 51's classifier with idea 56's settings, on the training views
    picks     the classifier's pick for every training view (the cache) and every held-out view
    merge     d_max on the inner cap, then the merged pick of every held-out view
    score     nosp_pred_eval root mode: merged, classifier and best constant, the same rays for all
    summary   the gate (the worst of the seeds, per mesh), the report and the verdict

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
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
# Appended, not inserted: each of these folders holds a run_flow.py, and this idea's own must win.
_idea51_scripts = _playground / "51_cost_model_distillation" / "scripts"
for _other in (_playground / "56_classifier_vs_sah" / "scripts", _idea51_scripts):
    if str(_other) not in sys.path:
        sys.path.append(str(_other))

import cache_core as Q  # noqa: E402
import classifier_core as K  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import rank_candidates as R  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_surrogate as T  # type: ignore # noqa: E402
from dataset_preprocessor import (NormalizationStats, compute_norm_stats, compute_unit_directions,  # type: ignore # noqa: E402
                                  encode_pose_direction_logdist_rot6d, make_splits, read_dataset)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "classifier_onion.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
GATE_SPLIT: str = CFG["gate_split"]
SPLITS: Tuple[str, ...] = (GATE_SPLIT, *CFG["reported_splits"])
CACHE = S.CACHE
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # the repository's frozen cost weights

GATE = ("for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 training seeds: on the held-out "
        "unseen directions (cap_holdout), pooled merged cost / pooled SAH cost < 1, and the upper bound of its 95 % "
        "bootstrap CI, resampling whole directions, < 1")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", CFG["gate_max_ratio"]),
              Criterion("ratio_vs_sah_ci_upper", "<", CFG["gate_max_ci_upper"])),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3)",
    min_units=len(MESHES), model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # a rejected pick is scored as the SAH tree, so SAH is among the merged outcomes
    baseline="SAH, traced by nosp_pred_eval on the same views and rays; the classifier alone, the best constant cell "
             "and the hit rate are reported beside it",
    notes="pooled nosp_pred_eval pred_cost / sah_cost_rebuilt over the cap_holdout held-out views, per mesh, with the "
          "worst of 3 training seeds; interleaved reported, not gated; frozen in plan_merge_ideas_66_70.md section 69")

DECLARED = "Gate frozen in .ignore/implementation/plan_merge_ideas_66_70.md (section 69, owner round 11), before any code or run"

# What this flow runs of idea 51 and idea 56. import_scan does not follow another idea's folder, so nothing else
# ties a verdict here to these bytes. A change there refuses the run until this table is updated.
IDEA51_PINS = {"rank_candidates.py": "b8943376de5477caeabf018d3302e6c566dc73656afafcc12343ddf18b1be783",
               "train_surrogate.py": "dbd7fc84ff2f5ab4b33efd965fa67e4f4bd1665b06f48f6fb18cb6b9794ab011"}


def pin_problems(folder: Path = _idea51_scripts) -> List[str]:
    return [name for name, sha in IDEA51_PINS.items()
            if hashlib.sha256((folder / name).read_bytes()).hexdigest() != sha]


# -- helpers --------------------------------------------------------------------------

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


def dataset_tag(mesh: str, views: int, rays: int, seed: int, shells: str) -> str:
    """Same layout as _shared/stages.datagen for the bunny, so the bunny's cache entry is idea 56's."""
    return f"{mesh}_v{views}_r{rays}_seed{seed}_shells{shells.replace(',', '-')}"


def unit_name(mesh: str, split: str, seed: object) -> str:
    return f"{mesh}/{split}/{seed}"


def _records(path: Path) -> np.ndarray:
    _, records = read_dataset(path)
    if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(len(records))).all():
        raise fc.StepFailed(f"{path.name}: the view ids are not the row numbers; the candidates would go to the wrong views")
    return records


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


def _column(views: Mapping[str, Mapping[str, float]], order: Sequence[int], key: str) -> np.ndarray:
    return np.array([float(views[str(v)][key]) for v in order], np.float64)


def _check_lattice_is_new(ctx: Context, records: np.ndarray, heldout: np.ndarray) -> None:
    """Idea 56's check, for the bunny: the gate directions must not be idea 51's. Geometry only, no cost."""
    exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
    count = int(CFG["idea51_views"])
    dump = ctx.stage_dir / "idea51_poses.csv"
    fc.run([exe, "--dump-poses", dump, "--views", str(count), "--radius-scales", ctx.p["shells"],
            "--seed", str(ctx.p["datagen_seed"])], log=ctx.stage_dir / "dump_idea51_poses.log")
    gate_directions = compute_unit_directions(records[heldout], compute_norm_stats(records))
    angles = K.nearest_angles_deg(gate_directions, K.read_dump_directions(dump, count))
    ctx.metrics["gate_direction_min_angle_to_idea51_deg"] = round(float(angles.min()), 3)
    limit = float(CFG["min_angle_from_idea51_deg"])
    if ctx.mode == "full" and angles.min() < limit:
        raise fc.StepFailed(f"a gate direction is {angles.min():.3f} degrees from one of idea 51's, under {limit}: "
                            "these are not new views, so the run would replay a known number")


def _score(ctx: Context, mesh: str, name: str, rows: Sequence[Sequence[float]],
           fingerprint: Optional[Tuple[str, str]]) -> Tuple[Dict, Optional[Dict]]:
    """Fingerprinted root CSV -> nosp_pred_eval -> {view: its measured row}. The tool's own eta gate decides
    nothing here. `fingerprint` is (path, sha256) of the graph that chose the rows; None for a baseline."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    ds = Path(ctx.out["datasets"][mesh])
    sha = po.sha256_file(ds)
    pred = ctx.stage_dir / f"{name}.csv"
    path, model_sha = fingerprint if fingerprint else ("none", f"baseline:{name}")
    prov = po.write_predictions_csv(pred, "root", rows, onnx=Path(path), model_sha256=model_sha, train_sha256=sha,
                                    eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ds, "--predictions", pred, "--out", prefix, "--split-name", name, *mesh_args(mesh)],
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


# -- stages -----------------------------------------------------------------------------

def datagen() -> Stage:
    def fn(ctx: Context):
        if ctx.dataset_override is not None:
            raise fc.StepFailed("--dataset is not used by this flow: it has one dataset per mesh, each generated or reused")
        S.require_binary("nosp_datagen.exe", "nosp_datagen (dataset generator)")
        out: Dict[str, str] = {}
        for mesh in MESHES:
            views = int(ctx.p["views_by_mesh"][mesh])
            tag = dataset_tag(mesh, views, int(ctx.p["rays"]), int(ctx.p["datagen_seed"]), ctx.p["shells"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = fc.ensure_dataset(CACHE / f"{tag}.nospds", views=views, radius_scales=ctx.p["shells"],
                                     rays=int(ctx.p["rays"]), seed=int(ctx.p["datagen_seed"]), log_dir=folder,
                                     extra_args=mesh_args(mesh))
            out[mesh] = str(path)
        return {"datasets": out}
    return Stage("datagen", fn, "nosp_datagen per mesh: bunny v1080 (idea 56's cache), dragons v1000 with --mesh")


def prepare() -> Stage:
    """Per mesh and split: the splits, each one's pose normalization and best constant cell, from training views.
    The validation rows make_splits returns are never read."""
    def fn(ctx: Context):
        changed = pin_problems()
        if changed:
            raise fc.StepFailed(f"idea 51's {changed} no longer match IDEA51_PINS: this would not be the arm it reported")
        directions_out: Dict[str, Dict[str, Dict[str, Any]]] = {}
        shells = len(ctx.p["shells"].split(","))
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
            if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
                raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                    f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
            directions = int(ctx.p["views_by_mesh"][mesh])
            records = _records(ds)
            want = directions * shells
            if int(prov["orbit_view_count"]) != directions or len(records) != want:
                raise fc.StepFailed(f"{ds.name} has {prov['orbit_view_count']} directions and {len(records)} views; "
                                    f"this flow needs {directions} and {want}")
            costs = np.asarray(records["costVector"], np.float64)
            sah = np.asarray(records["sahCost"], np.float64)
            if costs.shape[1] != R.CANDIDATE_COUNT:
                raise fc.StepFailed(f"the cost vector has {costs.shape[1]} cells, this flow's candidates are {R.CANDIDATE_COUNT}")
            per_split: Dict[str, Dict[str, Any]] = {}
            for split in SPLITS:
                parts = make_splits(records, split, stats=compute_norm_stats(records))
                train_rows, heldout = np.asarray(parts.train, np.int64), np.asarray(parts.test, np.int64)
                if not len(train_rows) or not len(heldout):
                    raise fc.StepFailed(f"{mesh} {split}: {len(train_rows)} training and {len(heldout)} held-out views")
                shared = K.shared_directions(train_rows, heldout, directions)
                if shared:
                    raise fc.StepFailed(f"{mesh} {split}: {len(shared)} held-out directions are also in training, "
                                        f"e.g. {shared[:8]}: these are not unseen directions")
                stats = ctx.stage_dir / mesh / f"norm_stats_{split}.json"
                stats.parent.mkdir(parents=True, exist_ok=True)
                compute_norm_stats(records[train_rows]).save(stats)
                constant = T.best_constant(costs[train_rows], sah[train_rows])
                per_split[split] = {"train": train_rows.tolist(), "heldout": heldout.tolist(), "stats": str(stats),
                                    "constant": int(constant)}
                ctx.metrics[f"heldout_views_{mesh}_{split}"] = float(len(heldout))
                ctx.metrics[f"constant_cell_{mesh}_{split}"] = float(constant)
                if mesh == "bunny" and split == GATE_SPLIT:
                    _check_lattice_is_new(ctx, records, heldout)
            directions_out[mesh] = per_split
        return {"splits": directions_out}
    return Stage("prepare", fn, "splits, pose normalization and best constant cell from training views; refuses seen directions")


def train() -> Stage:
    def fn(ctx: Context):
        _require_runtime()
        models: Dict[str, str] = {}
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            records = _records(ds)
            costs = np.asarray(records["costVector"], np.float64)
            for split in SPLITS:
                info = ctx.out["splits"][mesh][split]
                encoded = _encoded(records, Path(info["stats"]))
                rows = np.asarray(info["train"], np.int64)
                for seed in ctx.p["seeds"]:
                    got = T.train_classifier(encoded, costs, rows, seed=int(seed), epochs=int(ctx.p["epochs"]), cfg=CFG,
                                             out_dir=ctx.stage_dir / mesh / split / f"seed{seed}", dataset=ds)
                    print(f"{unit_name(mesh, split, seed)}: classifier loss {got['first_loss']:.4f} -> {got['final_loss']:.4f}",
                          flush=True)
                    models[unit_name(mesh, split, seed)] = got["onnx"]
                    ctx.metrics[f"parameters_classifier_{mesh}"] = float(got["parameters"])
        return {"models": models}
    return Stage("train", fn, "idea 51's classifier per mesh x split x seed, on the training views only")


def picks() -> Stage:
    """The classifier's pick for every training view (the cache) and every held-out view. Only candidate ids leave."""
    def fn(ctx: Context):
        _require_runtime()
        chosen: Dict[str, Dict[str, List[int]]] = {}
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            records = _records(ds)
            sha = po.sha256_file(ds)
            for split in SPLITS:
                info = ctx.out["splits"][mesh][split]
                encoded = _encoded(records, Path(info["stats"]))
                for seed in ctx.p["seeds"]:
                    unit = unit_name(mesh, split, seed)
                    graph = Path(ctx.out["models"][unit])
                    if po.train_dataset_sha(graph) != sha:
                        raise fc.StepFailed(f"{graph} is not bound to {ds}")
                    classifier = R.open_classifier(graph)
                    chosen[unit] = {
                        "train": [R.pick_direct(encoded[v], classifier) for v in info["train"]],
                        "heldout": [R.pick_direct(encoded[v], classifier) for v in info["heldout"]],
                    }
        path = ctx.stage_dir / "picks.json"
        path.write_text(json.dumps(chosen), encoding="utf-8")
        return {"picks": str(path)}
    return Stage("picks", fn, "the classifier's candidate ids on the training views (cache) and held-out views")


def merge() -> Stage:
    """d_max on the inner cap of training directions, then the merged pick of every held-out view."""
    def fn(ctx: Context):
        picks_all = json.loads(Path(ctx.out["picks"]).read_text(encoding="utf-8"))
        k = int(CFG["neighbours"])
        level = float(CFG["ci_level"])
        limit = float(CFG["d_max_upper_limit"])
        merged: Dict[str, Dict[str, Any]] = {}
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            records = _records(ds)
            directions = int(ctx.p["views_by_mesh"][mesh])
            costs = np.asarray(records["costVector"], np.float64)
            sah = np.asarray(records["sahCost"], np.float64)
            dirs = K.direction_ids(np.arange(len(records)), directions)
            height = compute_unit_directions(records, compute_norm_stats(records))[:, 1]
            for split in SPLITS:
                info = ctx.out["splits"][mesh][split]
                encoded = _encoded(records, Path(info["stats"]))
                train = np.asarray(info["train"], np.int64)
                heldout = np.asarray(info["heldout"], np.int64)
                inner_dirs = Q.inner_cap_directions(dirs[train], height[train], CFG["inner_cap_fraction"])
                in_inner = np.isin(dirs[train], inner_dirs)
                inner, cache = train[in_inner], train[~in_inner]
                if not len(cache):
                    raise fc.StepFailed(f"{mesh} {split}: the inner cap took every training direction; no cache is left")
                for seed in ctx.p["seeds"]:
                    unit = unit_name(mesh, split, seed)
                    train_picks = np.asarray(picks_all[unit]["train"], np.int64)
                    held_picks = np.asarray(picks_all[unit]["heldout"], np.int64)
                    cal = Q.neighbours(encoded[inner], dirs[inner], encoded[cache], dirs[cache],
                                       train_picks[~in_inner], k)
                    draws = K.split_bootstrap_draws(len(np.unique(dirs[inner])), int(ctx.p["resamples"]), int(CFG["bootstrap_seed"]))
                    d_max = Q.fit_d_max(cal, Q.scored_cost(costs, sah, cal.pick, inner),
                                        Q.scored_cost(costs, sah, train_picks[in_inner], inner),
                                        dirs[inner], draws, level, limit)
                    nb = Q.neighbours(encoded[heldout], dirs[heldout], encoded[train], dirs[train], train_picks, k)
                    hit = Q.hits(nb, d_max)
                    merged[unit] = {"d_max": d_max, "hits": int(hit.sum()), "hit_rate": float(hit.mean()),
                                    "inner_views": int(len(inner)), "cache_views": int(len(cache)),
                                    "heldout": heldout.tolist(), "merged": Q.merged_picks(nb, d_max, held_picks).tolist()}
                    ctx.metrics[f"hit_rate_{mesh}_{split}_seed{seed}"] = round(float(hit.mean()), 5)
                    if d_max is not None:
                        ctx.metrics[f"d_max_{mesh}_{split}_seed{seed}"] = round(d_max, 5)
        path = ctx.stage_dir / "merge.json"
        path.write_text(json.dumps(merged), encoding="utf-8")
        return {"merge": str(path)}
    return Stage("merge", fn, "d_max fitted on the inner cap; merged pick per held-out view (hit: cache, miss: classifier)")


def score() -> Stage:
    """One tool, the same views and rays. Every arm must trace the same SAH tree."""
    def fn(ctx: Context):
        merge_out = json.loads(Path(ctx.out["merge"]).read_text(encoding="utf-8"))
        picks_all = json.loads(Path(ctx.out["picks"]).read_text(encoding="utf-8"))
        arms: Dict[str, Dict] = {}
        provenance = []
        for mesh in MESHES:
            for split in SPLITS:
                info = ctx.out["splits"][mesh][split]
                heldout = info["heldout"]
                prefix = f"{mesh}_{split}"
                views, _ = _score(ctx, mesh, f"{prefix}_constant", [R.root_row(v, info["constant"]) for v in heldout], None)
                _same_views(views, heldout, f"{prefix} constant")
                arms[f"{prefix}_constant"] = {"views": {str(v): row for v, row in views.items()}}
                for seed in ctx.p["seeds"]:
                    unit = unit_name(mesh, split, seed)
                    graph = ctx.out["models"][unit]
                    fingerprint = (graph, po.sha256_file(Path(graph)))
                    for arm, candidates in (("classifier", picks_all[unit]["heldout"]), ("merged", merge_out[unit]["merged"])):
                        name = f"{prefix}_seed{seed}_{arm}"
                        views, prov = _score(ctx, mesh, name, [R.root_row(v, c) for v, c in zip(heldout, candidates)], fingerprint)
                        _same_views(views, heldout, name)
                        provenance.append(prov)
                        for view, row in views.items():
                            if row["sah"] != arms[f"{prefix}_constant"]["views"][str(view)]["sah"]:
                                raise fc.StepFailed(f"{name} view {view}: the arms did not trace the same rays")
                        arms[name] = {"views": {str(v): row for v, row in views.items()}}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(arms), encoding="utf-8")
        return {"arms": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "merged, classifier and best constant: nosp_pred_eval root mode on the same views and rays")


def _measure(ctx: Context, arms: Mapping[str, Any], merge_out: Mapping[str, Any], mesh: str, split: str,
             seeds: Sequence[Any]) -> Dict[str, Any]:
    """Every ratio of one mesh and split, bootstrapped over whole held-out directions with shared draws."""
    heldout = np.asarray(ctx.out["splits"][mesh][split]["heldout"], np.int64)
    dirs = K.direction_ids(heldout, int(ctx.p["views_by_mesh"][mesh]))
    draws = K.split_bootstrap_draws(len(np.unique(dirs)), int(ctx.p["resamples"]), int(CFG["bootstrap_seed"]))
    level = float(CFG["ci_level"])
    constant_arm = arms[f"{mesh}_{split}_constant"]["views"]
    sah = _column(constant_arm, heldout, "sah")
    measured: Dict[str, Any] = {"views": int(len(heldout)), "directions": int(draws.shape[1]),
                                "constant_vs_sah": K.ratio_ci(_column(constant_arm, heldout, "cost"), sah, dirs, draws, level),
                                "seeds": {}}
    for seed in seeds:
        unit = unit_name(mesh, split, seed)
        classifier_arm = arms[f"{mesh}_{split}_seed{seed}_classifier"]["views"]
        merged_arm = arms[f"{mesh}_{split}_seed{seed}_merged"]["views"]
        cost_merged = _column(merged_arm, heldout, "cost")
        cost_classifier = _column(classifier_arm, heldout, "cost")
        measured["seeds"][str(seed)] = {
            "merged_vs_sah": K.ratio_ci(cost_merged, sah, dirs, draws, level),
            "classifier_vs_sah": K.ratio_ci(cost_classifier, sah, dirs, draws, level),
            "merged_vs_classifier": K.ratio_ci(cost_merged, cost_classifier, dirs, draws, level),
            "hit_rate": float(merge_out[unit]["hit_rate"]),
            "d_max": merge_out[unit]["d_max"],
            "rejected_merged": int(np.sum(_column(merged_arm, heldout, "degenerate") > 0)),
        }
    return measured


def _ci_text(ci: Sequence[float]) -> str:
    return f"{ci[0]:.5f} [{ci[1]:.5f}, {ci[2]:.5f}]"


def summary() -> Stage:
    def fn(ctx: Context):
        arms = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        merge_out = json.loads(Path(ctx.out["merge"]).read_text(encoding="utf-8"))
        seeds = list(ctx.p["seeds"])
        measured = {mesh: {split: _measure(ctx, arms, merge_out, mesh, split, seeds) for split in SPLITS} for mesh in MESHES}
        rows = []
        for mesh in MESHES:
            gate = measured[mesh][GATE_SPLIT]
            points = [gate["seeds"][str(s)]["merged_vs_sah"][0] for s in seeds]
            uppers = [gate["seeds"][str(s)]["merged_vs_sah"][2] for s in seeds]
            worst = int(np.argmax(points))
            rows.append({"unit": mesh, "ratio_vs_sah": float(np.max(points)),
                         "ratio_vs_sah_ci_upper": float(np.max(uppers)), "worst_seed": seeds[worst]})
        result = GATE_SPEC.evaluate(rows, expected=len(MESHES))
        notes = []
        for mesh in MESHES:
            for split in SPLITS:
                one = measured[mesh][split]
                ctx.metrics[f"constant_vs_sah_{mesh}_{split}"] = round(one["constant_vs_sah"][0], 5)
                for seed in seeds:
                    got = one["seeds"][str(seed)]
                    ctx.metrics[f"merged_vs_sah_{mesh}_{split}_seed{seed}"] = round(got["merged_vs_sah"][0], 5)
                    ctx.metrics[f"merged_vs_sah_ci_upper_{mesh}_{split}_seed{seed}"] = round(got["merged_vs_sah"][2], 5)
                    ctx.metrics[f"classifier_vs_sah_{mesh}_{split}_seed{seed}"] = round(got["classifier_vs_sah"][0], 5)
                    if split == GATE_SPLIT:
                        notes.append(f"{mesh}/{seed} {got['merged_vs_sah'][0]:.4f}")
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"gate: {GATE}", "", f"{DECLARED}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} meshes pass**", ""]
        for split in SPLITS:
            gated = split == GATE_SPLIT
            lines += [f"## {'Gated' if gated else 'Reported, not gated'}: {split}", "",
                      "| mesh | seed | merged / SAH [95 % CI] | classifier / SAH [95 % CI] | merged / classifier [95 % CI] | "
                      "hit rate | d_max | rejected merged picks |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
            for mesh in MESHES:
                for seed in seeds:
                    got = measured[mesh][split]["seeds"][str(seed)]
                    d_text = "none" if got["d_max"] is None else f"{got['d_max']:.5f}"
                    lines.append(f"| {mesh} | {seed} | {_ci_text(got['merged_vs_sah'])} | {_ci_text(got['classifier_vs_sah'])} | "
                                 f"{_ci_text(got['merged_vs_classifier'])} | {got['hit_rate']:.4f} | {d_text} | "
                                 f"{got['rejected_merged']} |")
            lines += ["", "Best constant cell / SAH, per mesh: " + "; ".join(
                f"{mesh} {_ci_text(measured[mesh][split]['constant_vs_sah'])}" for mesh in MESHES), ""]
        lines += ["## What this does not show", "",
                  "- Cost is the frozen Ct * box + Ci * tri proxy, not wall time. Inference, the lookup and the cache's "
                  "memory are not charged.",
                  "- d_max is fitted on the classifier's own picks for the inner cap. Those views are training views, so the "
                  "classifier has seen them: the fit is in-sample for the classifier, and held-out views play no part in it.",
                  "- A hit reuses a pick found on other directions. The bootstrap covers which directions were sampled, on "
                  "one cap, fixed rays and one trained model per seed.",
                  "- A rejected pick costs the SAH tree's, as in the other arms.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        note = f"merged / SAH, worst seed per mesh: {'; '.join(notes)}. {DECLARED}"
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(shells=CFG["shells"], datagen_seed=CFG["datagen_seed"], config=CFG),
        full=dict(views_by_mesh=CFG["views"], rays=CFG["rays"], epochs=CFG["epochs"], seeds=CFG["seeds"],
                  resamples=CFG["bootstrap_resamples"]),
        quick=dict(views_by_mesh={mesh: CFG["quick"]["views"] for mesh in MESHES}, rays=CFG["quick"]["rays"],
                   epochs=CFG["quick"]["epochs"], seeds=CFG["quick"]["seeds"], resamples=CFG["quick"]["resamples"]),
    ),
    stages=[datagen(), prepare(), train(), picks(), merge(), score(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
