"""
Idea 68 - model tree onion cache: idea 09's model tree, with a cache of training trees looked up by camera
pose, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_merge_ideas_66_70.md (section 68, rules in section 0).

Idea 67 picks one tree per direction cell. This flow asks a finer question: a held-out view may reuse the
depth-2 tree of a training view that looked almost the same, when its 5 nearest cached keys agree on the root
axis. Per mesh and seed:

    datasets  nosp_datagen: 1024 views, 64 rays, seed 1337 (bunny, dragon_res4, dragon_res3)
    labels    nosp_hier_datagen: idea 09's depth-3 label trees, on the dataset's poses
    train     train_recursive_predictor.py: idea 09's recipe, seeds 1337, 7, 42; 256 views held out
    rollouts  the deployed model's depth-2 tree on every view (idea 60's StepSession and rollout)
    cache     d_max calibrated on 15 % of the training views, then the held-out views scored by
              nosp_pred_eval tree mode: merged (cache on a hit, model on a miss) and model only
    summary   the gate, plus hit rate, model-only ratio, the cells' CI and the degenerate counts

Rule 9: this flow draws no random numbers. The cell-cluster bootstrap is idea 67's tree_table (split_cell_draws).

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import pickle
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Idea 60's rollout and oracle modules: its folder goes first, since idea 43 has modules of the same names.
_idea60 = _playground / "60_rollback_vs_sah" / "scripts"
if str(_idea60) not in sys.path:
    sys.path.insert(0, str(_idea60))
# Idea 65's cell index and idea 67's cell-cluster bootstrap: appended, so nothing of their folders shadows this flow.
for _other in ("65_structure_bucket_table", "67_model_tree_bucket_table"):
    _path = _playground / _other / "scripts"
    if str(_path) not in sys.path:
        sys.path.append(str(_path))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import rollback_oracle as O  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import table_core as T  # type: ignore # noqa: E402
import train_rollback as TR  # noqa: E402
import onion_tree_core as OC  # noqa: E402
import tree_table as M  # type: ignore # noqa: E402  (idea 67's cell-cluster bootstrap)
from dataset_preprocessor import compute_norm_stats, compute_radii, compute_unit_directions, read_dataset  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "onion_tree.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
SEEDS: Tuple[int, ...] = tuple(CFG["seeds"])
LEVELS = int(CFG["levels"])
LABEL_DEPTH = int(CFG["labels_max_depth"])
CELLS_PER_SIDE = int(CFG["cells_per_side"])
EXPECTED_CT, EXPECTED_CI = float(CFG["ct"]), float(CFG["ci"])  # the repository's frozen cost weights (as idea 60)

GATE = ("for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out "
        "views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", CFG["gate_max_ratio"]),
              Criterion("ratio_vs_sah_ci_upper", "<", CFG["gate_max_ratio"])),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3)",
    min_units=len(MESHES), model_scored=True, min_seeds_full=3, min_views_full=256,
    baseline_nested=False,
    baseline="the SAH tree nosp_pred_eval rebuilds on the same held-out views and rays; the model's own tree reported beside it",
    notes="pooled nosp_pred_eval tree-mode pred_cost of the merged trees (cache on a hit, model on a miss) / pooled "
          "sah_cost_rebuilt over the held-out views of the three seeds; 95 % CI over whole direction cells; "
          "gate declared in .ignore/implementation/plan_merge_ideas_66_70.md (owner round 11 of owner_decisions.md) "
          "before any run")

DECLARED = "Gate declared in .ignore/implementation/plan_merge_ideas_66_70.md (owner round 11), before any run"


# -- helpers ----------------------------------------------------------------------------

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


def dataset_tag(mesh: str, views: int, rays: int, seed: int) -> str:
    return f"{mesh}_v{views}_r{rays}_seed{seed}_fixed"


def _require_runtime() -> None:
    try:
        import onnx  # noqa: F401
        import onnxruntime  # noqa: F401
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")


def _retarget(tree: O.Tree, view: int) -> O.Tree:
    """A cached tree used for another view: the same planes, the view id of the query."""
    return O.effective(O.Tree(int(view), tree.splits, tree.refused))


def _axes(trees: Mapping[int, O.Tree], views: Sequence[int]) -> List[int]:
    return [OC.root_axis_of([(s.node, s.axis) for s in O.effective(trees[int(v)]).splits]) for v in views]


def _score_tree(ctx: Context, name: str, rows: Sequence[Sequence[float]], graph: Path, hier: Path,
                dataset: Path) -> Tuple[Dict[int, float], Dict[int, float], int, Dict[str, Any]]:
    """Fingerprinted tree CSV -> nosp_pred_eval tree mode. Returns ({view: pred_cost}, {view: sah_cost_rebuilt},
    degenerate views, the prediction provenance as a dict). The tool's own eta gate decides nothing here, so no
    --required-eta is passed."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(dataset)
    pred = ctx.stage_dir / f"{name}.csv"
    prov = po.write_predictions_csv(pred, "tree", rows, onnx=graph, model_sha256=po.sha256_file(graph),
                                    train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", dataset, "--hier", hier, "--predictions", pred, "--out", prefix,
                   "--split-name", name], log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = list(csv.DictReader(f))
    pred_cost = {int(r["view_id"]): float(r["pred_cost"]) for r in views}
    sah_cost = {int(r["view_id"]): float(r["sah_cost_rebuilt"]) for r in views}
    return pred_cost, sah_cost, sum(int(r["degenerate"]) > 0 for r in views), prov.__dict__


def _same_views(got: Mapping[int, float], views: Sequence[int], name: str) -> None:
    if set(got) != {int(v) for v in views}:
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ {int(v) for v in views})[:8]}")


# -- stages -----------------------------------------------------------------------------

def datasets() -> Stage:
    """nosp_datagen per mesh, through the shared cache. The cost weights must be the repository's."""
    def fn(ctx: Context):
        out: Dict[str, str] = {}
        paths: Dict[str, str] = {}
        cache = fc.PLAYGROUND / "_cache" / "datasets"
        for mesh in MESHES:
            tag = dataset_tag(mesh, int(ctx.p["views"]), int(ctx.p["rays"]), int(ctx.p["datagen_seed"]))
            ds = fc.ensure_dataset(cache / f"{tag}.nospds", views=int(ctx.p["views"]), radius_scales=None,
                                   rays=int(ctx.p["rays"]), seed=int(ctx.p["datagen_seed"]), log_dir=ctx.stage_dir,
                                   extra_args=mesh_args(mesh))
            prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
            if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
                raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                    f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
            out[mesh] = str(ds)
            paths[mesh] = str(prov["mesh_path"])
        return {"datasets": out, "mesh_paths": paths}
    return Stage("datasets", fn, "nosp_datagen per mesh, 1024 views x 64 rays, seed 1337 (cached)")


def labels() -> Stage:
    """Idea 09's label trees on each dataset's poses, to depth 3 (idea 09's labels)."""
    def fn(ctx: Context):
        exe = S.require_binary(O.AXIS_LABELS, "recursive-node-wise-predictor")
        out: Dict[str, str] = {}
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            hier = ctx.stage_dir / f"{mesh}.hier"
            fc.run([exe, *mesh_args(mesh), "--out", hier, "--dataset", ds, "--views", str(ctx.p["views"]),
                    "--rays", str(ctx.p["rays"]), "--seed", str(ctx.p["datagen_seed"]), "--max-depth", str(LABEL_DEPTH)],
                   log=ctx.stage_dir / f"{mesh}_hier_datagen.log")
            if not hier.is_file():
                raise fc.StepFailed(f"nosp_hier_datagen wrote no label file for {mesh}")
            out[mesh] = str(hier)
        return {"hiers": out}
    return Stage("labels", fn, "nosp_hier_datagen per mesh: idea 09's depth-3 label trees")


def train() -> Stage:
    """Idea 09's recipe, by its own script, per mesh and seed. The split must agree across seeds."""
    def fn(ctx: Context):
        _require_runtime()
        from onnx_provenance import provenance_for_dataset, stamp_onnx  # type: ignore
        models: Dict[str, Dict[str, str]] = {}
        splits: Dict[str, Dict[str, List[int]]] = {}
        views = int(ctx.p["views"])
        for mesh in MESHES:
            ds, hier = Path(ctx.out["datasets"][mesh]), Path(ctx.out["hiers"][mesh])
            hier_sha = po.sha256_file(hier)
            split = None
            models[mesh] = {}
            for seed in SEEDS:
                out_dir = ctx.stage_dir / mesh / f"seed{seed}"
                fc.run([fc.PY, fc.TRAINING / "train_recursive_predictor.py", "--hier", hier, "--mesh", ctx.out["mesh_paths"][mesh],
                        "--out-dir", out_dir, "--seed", str(seed), "--epochs", str(ctx.p["epochs"]),
                        "--views-holdout", str(ctx.p["views_holdout"]), "--device", "cpu"],
                       log=ctx.stage_dir / f"train_{mesh}_seed{seed}.log")
                run = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
                if run["hier_sha256"] != hier_sha:
                    raise fc.StepFailed(f"{mesh} seed {seed} did not train on {hier.name}")
                if int(run["split_seed"]) != int(CFG["split_seed"]):
                    raise fc.StepFailed(f"the trainer's split seed is {run['split_seed']}; configs record {CFG['split_seed']}")
                this = {"train": [int(v) for v in run["train_view_indices"]],
                        "heldout": [int(v) for v in run["holdout_view_indices"]]}
                if sorted(this["train"] + this["heldout"]) != list(range(views)):
                    raise fc.StepFailed(f"{mesh} seed {seed}: the trainer's split does not cover the {views} views once")
                if split is not None and this != split:
                    raise fc.StepFailed(f"{mesh} seed {seed} split the views differently from the seed before it")
                split = this
                graph = out_dir / "model.onnx"
                stamp_onnx(graph, provenance_for_dataset(str(ds)))
                models[mesh][str(seed)] = str(graph)
            splits[mesh] = split
        return {"models": models, "splits": splits}
    return Stage("train", fn, "train_recursive_predictor.py per mesh x seed: idea 09's recipe, on the training views")


def rollouts() -> Stage:
    """The deployed model's depth-2 tree on every view, per mesh and seed (idea 60's StepSession and rollout)."""
    def fn(ctx: Context):
        _require_runtime()
        exe = S.require_binary(O.TREE_TOOL, "recursive-node-wise-with-view-selection")
        trees: Dict[str, Dict[str, Dict[int, O.Tree]]] = {}
        views = list(range(int(ctx.p["views"])))
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            walk = O.tree_walker(exe, ds, ctx.stage_dir / mesh / "walks")
            sha = po.sha256_file(ds)
            trees[mesh] = {}
            for seed in SEEDS:
                graph = Path(ctx.out["models"][mesh][str(seed)])
                if po.train_dataset_sha(graph) != sha:
                    raise fc.StepFailed(f"{graph} is not bound to {ds.name}")
                step = TR.StepSession(graph)
                rolled = TR.rollout(views, step, LEVELS, walk, f"{mesh}_seed{seed}")
                trees[mesh][str(seed)] = {int(v): tree for v, (tree, _) in rolled.items()}
        path = ctx.stage_dir / "trees.pkl"
        with open(path, "wb") as f:
            pickle.dump(trees, f)
        return {"trees": str(path)}
    return Stage("rollouts", fn, f"the model's depth-{LEVELS} tree per view, per mesh and seed")


def cache() -> Stage:
    """d_max on the calibration slice, then the held-out views: merged and model-only, both scored by
    nosp_pred_eval tree mode with the same rays and the same SAH rebuilds."""
    def fn(ctx: Context):
        with open(ctx.out["trees"], "rb") as f:
            trees = pickle.load(f)
        results: Dict[str, Any] = {}
        arrays: Dict[str, Dict[str, Any]] = {}
        provenance: List[Dict[str, Any]] = []
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            hier = Path(ctx.out["hiers"][mesh])
            records = read_dataset(ds)[1]
            if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(len(records))).all():
                raise fc.StepFailed(f"{ds.name}: the view ids are not the row numbers")
            stats = compute_norm_stats(records)
            dirs = compute_unit_directions(records, stats)
            keys = OC.view_keys(dirs, compute_radii(records, stats))
            cells = T.cell_index(dirs, CELLS_PER_SIDE)
            results[mesh] = {"seeds": {}}
            arrays[mesh] = {"cost": [], "sah": [], "cells": [], "views": []}
            for seed in SEEDS:
                graph = Path(ctx.out["models"][mesh][str(seed)])
                tree_of = trees[mesh][str(seed)]
                split = ctx.out["splits"][mesh]
                train_views, heldout = np.asarray(split["train"], np.int64), np.asarray(split["heldout"], np.int64)
                cache_fit, calib = OC.calibration_split(keys, train_views)
                tag = f"{mesh}_seed{seed}"

                # d_max: the calibration views against a cache of the other training directions
                cache_axes = _axes(tree_of, cache_fit)
                _, dist = OC.nearest_keys(keys[cache_fit], keys[calib])
                candidates = OC.quantile_candidates(dist[:, 0])
                pooled: List[float] = []
                for k, d in enumerate(candidates):
                    hit, source, _ = OC.lookup(keys[cache_fit], cache_axes, keys[calib], float(d))
                    picked = OC.pick_trees(hit, source, [tree_of[int(v)] for v in cache_fit],
                                           [tree_of[int(v)] for v in calib])
                    rows = O.rows_of(_retarget(t, int(v)) for t, v in zip(picked, calib))
                    cal_cost, _, _, cal_prov = _score_tree(ctx, f"{tag}_cal{k}", rows, graph, hier, ds)
                    _same_views(cal_cost, calib, f"{tag} calibration {k}")
                    provenance.append(cal_prov)
                    pooled.append(float(sum(cal_cost.values())))
                index, d_max = OC.choose_d_max(candidates, pooled)

                # held-out views: the cache is every training view
                all_axes = _axes(tree_of, train_views)
                hit, source, _ = OC.lookup(keys[train_views], all_axes, keys[heldout], d_max)
                picked = OC.pick_trees(hit, source, [tree_of[int(v)] for v in train_views],
                                       [tree_of[int(v)] for v in heldout])
                merged_rows = O.rows_of(_retarget(t, int(v)) for t, v in zip(picked, heldout))
                merged, sah, degenerate, merged_prov = _score_tree(ctx, f"{tag}_merged", merged_rows, graph, hier, ds)
                _same_views(merged, heldout, f"{tag} merged")
                provenance.append(merged_prov)
                model_rows = O.rows_of(_retarget(tree_of[int(v)], int(v)) for v in heldout)
                model, model_sah, model_degenerate, model_prov = _score_tree(ctx, f"{tag}_model", model_rows, graph, hier, ds)
                _same_views(model, heldout, f"{tag} model")
                provenance.append(model_prov)
                if any(abs(model_sah[v] - sah[v]) > 1e-9 * max(1.0, abs(sah[v])) for v in sah):
                    raise fc.StepFailed(f"{tag}: the merged and model arms were not scored against the same SAH trees")

                order = [int(v) for v in heldout]
                results[mesh]["seeds"][str(seed)] = {
                    "d_max": d_max, "d_candidates": [float(c) for c in candidates], "calibration_index": index,
                    "calibration_views": int(len(calib)), "cache_views": int(len(cache_fit)),
                    "heldout_views": int(len(heldout)), "hit_rate": float(hit.mean()),
                    "merged_vs_sah": float(sum(merged[v] for v in order) / sum(sah[v] for v in order)),
                    "model_vs_sah": float(sum(model[v] for v in order) / sum(model_sah[v] for v in order)),
                    "degenerate_merged": int(degenerate), "degenerate_model": int(model_degenerate)}
                arrays[mesh]["cost"] += [merged[v] for v in order]
                arrays[mesh]["sah"] += [sah[v] for v in order]
                arrays[mesh]["cells"] += [int(cells[v]) for v in order]
                arrays[mesh]["views"] += [f"{seed}:{v}" for v in order]
                arrays[mesh].setdefault("model_cost", []).extend(model[v] for v in order)
                ctx.metrics[f"d_max_{mesh}_seed{seed}"] = round(d_max, 6)
                ctx.metrics[f"hit_rate_{mesh}_seed{seed}"] = round(float(hit.mean()), 5)

            # the mesh row pools its seeds; the CI resamples whole direction cells of the pooled views
            cost, sah_v, cell_v = (np.asarray(arrays[mesh][k], np.float64 if k != "cells" else np.int64)
                                   for k in ("cost", "sah", "cells"))
            draws = M.split_cell_draws(len(np.unique(cell_v)), int(ctx.p["resamples"]), int(CFG["bootstrap_seed"]))
            ci = M.cell_cluster_ci(cost, sah_v, cell_v, draws, float(CFG["ci_level"]))  # tree_table.Ci dataclass
            point, low, high = ci.ratio, ci.low, ci.high
            results[mesh].update({"ratio_vs_sah": point, "ci_low": low, "ci_high": high,
                                  "model_vs_sah_pooled": float(sum(arrays[mesh]["model_cost"]) / sum(arrays[mesh]["sah"])),
                                  "hit_rate_pooled": float(np.mean([s["hit_rate"] for s in results[mesh]["seeds"].values()]))})
            for key in ("ratio_vs_sah", "ci_high", "model_vs_sah_pooled", "hit_rate_pooled"):
                ctx.metrics[f"{key}_{mesh}"] = round(float(results[mesh][key]), 6)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(results, indent=1), encoding="utf-8")
        return {"scores": str(path), "prediction_provenance": provenance}
    return Stage("cache", fn, "d_max on calibration views; merged and model-only held-out scores; cell-cluster CI")


def summary() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        rows = [{"unit": mesh, "ratio_vs_sah": scores[mesh]["ratio_vs_sah"], "ratio_vs_sah_ci_upper": scores[mesh]["ci_high"]}
                for mesh in MESHES]
        result = GATE_SPEC.evaluate(rows, expected=len(MESHES))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} meshes pass**", "",
                 "| mesh | merged / SAH [95 % CI] | gate | model only / SAH | hit rate | d_max per seed | held-out views per seed | degenerate (merged / model) |",
                 "|---|---:|---|---:|---:|---|---:|---|"]
        for mesh in MESHES:
            c = scores[mesh]
            ok = "pass" if c["ratio_vs_sah"] < CFG["gate_max_ratio"] and c["ci_high"] < CFG["gate_max_ratio"] else "fail"
            seeds = c["seeds"]
            dmax_text = " / ".join("%.4f" % seeds[s]["d_max"] for s in seeds)
            lines.append(f"| {mesh} | {c['ratio_vs_sah']:.5f} [{c['ci_low']:.5f}, {c['ci_high']:.5f}] | {ok} | "
                         f"{c['model_vs_sah_pooled']:.5f} | {c['hit_rate_pooled']:.5f} | "
                         f"{dmax_text} | "
                         f"{' / '.join(str(seeds[s]['heldout_views']) for s in seeds)} | "
                         f"{sum(seeds[s]['degenerate_merged'] for s in seeds)} / {sum(seeds[s]['degenerate_model'] for s in seeds)} |")
        lines += ["", "## Per seed (reported, not gated)", "", "| mesh | seed | merged / SAH | model only / SAH | hit rate | calibration views | cache views |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for mesh in MESHES:
            for seed, s in scores[mesh]["seeds"].items():
                lines.append(f"| {mesh} | {seed} | {s['merged_vs_sah']:.5f} | {s['model_vs_sah']:.5f} | {s['hit_rate']:.5f} | "
                             f"{s['calibration_views']} | {s['cache_views']} |")
        lines += ["", "## What this does not say", "",
                  "- A hit reuses another view's tree, so the cost of a hit is measured on the held-out view, not assumed.",
                  "- d_max is chosen on training views only, from 10 quantiles; the held-out views never choose it.",
                  "- The key is the raw join of the unit direction and the log distance; its parts carry no weight.",
                  "- The baseline is SAH. The model's own tree is reported beside it, and it is the miss rule.",
                  "- Counted costs only: no build time, memory or cache size is counted.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(datagen_seed=int(CFG["datagen_seed"]), seeds=list(SEEDS), config=CFG),
        full=dict(views=int(CFG["views"]), rays=int(CFG["rays"]), epochs=int(CFG["epochs"]),
                  views_holdout=int(CFG["views_holdout"]), resamples=int(CFG["bootstrap_resamples"])),
        quick=dict(views=30, rays=16, epochs=40, views_holdout=6, resamples=200),
    ),
    stages=[datasets(), labels(), train(), rollouts(), cache(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
