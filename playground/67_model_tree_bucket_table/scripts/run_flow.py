"""
Idea 67 - a direction table of model trees (idea 09's model, idea 60's rollout), on the shared pipeline engine.
Plan: .ignore/implementation/plan_merge_ideas_66_70.md, section 67 (owner round 11, declared before any run).

Idea 09 trains one model per seed; idea 60 rolls its trees out, one per view. This flow keeps one depth-2
tree per direction cell instead: idea 65's 96 cube-map cells. Per mesh and seed, each cell keeps the candidate
tree with the lowest pooled cost on the training views of that cell, found by cross-scoring every candidate
with nosp_pred_eval. A held-out view copies its cell's tree and is scored by the same tool, which also rebuilds
the SAH tree on the same views and rays. The gate is the merged cost over SAH, pooled over the three seeds.

    datasets   nosp_datagen per mesh: 1024 views x 64 rays, the fixed-radius orbit (cached)
    poses      nosp_datagen --dump-poses: the view directions the cells are cut from
    labels     nosp_hier_datagen: idea 09's label trees on the dataset's poses
    train      idea 09's trainer per seed; the split comes from its run.json
    rollouts   depth-2 trees of the deployed graph, on training and held-out views (idea 60's rollout)
    table      per cell, the candidates and their cross-scores on the cell's training views
    score      held-out views copy their cell's tree; the model's own trees are scored too
    summary    the gate (GateSpec), per-seed ratios, the cell-cluster CI, degenerate counts

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import pickle
import sys
from dataclasses import replace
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
# Idea 60's rollback_oracle and train_rollback come first: idea 43 has modules of the same names, not loaded here.
_rollback = _playground / "60_rollback_vs_sah" / "scripts"
if str(_rollback) not in sys.path:
    sys.path.insert(0, str(_rollback))
# Appended, not inserted: these folders hold a run_flow.py too, and this idea's own must win.
for _other in ("46_per_view_selection_regret_loss", "56_classifier_vs_sah", "65_structure_bucket_table"):
    _path = _playground / _other / "scripts"
    if str(_path) not in sys.path:
        sys.path.append(str(_path))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import rollback_oracle as O  # noqa: E402
import selector_core as C  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import table_core as T  # noqa: E402  (idea 65's 96 direction cells)
import train_rollback as TR  # noqa: E402
import tree_table as M  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "tree.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
LEVELS = int(CFG["levels"])
CELLS_PER_SIDE = int(CFG["cells_per_side"])
EXPECTED_CT, EXPECTED_CI = float(CFG["ct"]), float(CFG["ci"])
MATCH_TOLERANCE = 1e-5  # relative: the same tree's cost from two calls of the same tool

if LEVELS != 2:
    raise ValueError(f"{CONFIG}: levels {LEVELS}: this idea's trees are depth 2")
if T.FACES * CELLS_PER_SIDE ** 2 != 96:
    raise ValueError(f"{CONFIG}: cells_per_side {CELLS_PER_SIDE} is not idea 65's 96 cells")

GATE = ("for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out views < 1, "
        "and the upper end of its 95 % cell-cluster bootstrap CI < 1")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", 1.0), Criterion("ratio_vs_sah_ci_upper", "<", 1.0)),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3):",
    min_units=len(MESHES),
    baseline="the SAH tree nosp_pred_eval rebuilds on the same held-out views and rays",
    baseline_nested=False, model_scored=True, min_views_full=256, min_seeds_full=3,
    notes="pooled nosp_pred_eval pred_cost over the held-out views of the three seeds / pooled sah_cost_rebuilt; "
          "the bootstrap resamples whole direction cells (96 cells, idea 65's table)")

DECLARED = "Gate declared in .ignore/implementation/plan_merge_ideas_66_70.md, section 67 (owner round 11), before any run"


# -- helpers --------------------------------------------------------------------------

def mesh_args(mesh: str) -> List[Any]:
    """The bunny is the tools' own SHA-checked default. Any other mesh is checked here, and passed by path."""
    entry = CFG["meshes"][mesh]
    if entry is None:
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise fc.StepFailed(f"{entry['path']} is missing")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def _provenance(dataset: Path) -> Dict[str, Any]:
    prov = json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))
    if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
        raise fc.StepFailed(f"{dataset.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                            f"this idea uses Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
    return prov


def _walk_exe():
    return S.require_binary(O.TREE_TOOL, "recursive-node-wise-with-view-selection")


def _directions(ctx: Context, mesh: str) -> np.ndarray:
    """(views, 3) unit directions, row = view id (read_poses refuses a list whose ids are not 0..N-1)."""
    return C.read_poses(Path(ctx.out["poses"][mesh])).directions


def _cells(ctx: Context, mesh: str) -> np.ndarray:
    """(views,) the direction cell of each view, idea 65's cell_index."""
    return T.cell_index(_directions(ctx, mesh), CELLS_PER_SIDE)


def _load_trees(ctx: Context) -> Dict[str, Dict[str, Dict[str, Dict[int, Tuple[O.Tree, object]]]]]:
    with open(ctx.out["trees"], "rb") as f:
        return pickle.load(f)


def _same_views(got: Any, views: Sequence[int], name: str) -> None:
    if set(got) != set(int(v) for v in views):
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ set(int(v) for v in views))[:8]}")


def _key(tree: O.Tree) -> Tuple[Tuple[int, int, float], ...]:
    """A tree's identity for the candidate list: its planes, in heap order."""
    return tuple((s.node, s.axis, s.t) for s in sorted(tree.splits, key=lambda s: s.node))


def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], graph: str, dataset: str, hier: str) -> Dict[str, Any]:
    """Tree rows -> nosp_pred_eval tree mode. Returns the pred_cost and sah_cost_rebuilt of each view that
    has rows, the degenerate count and the prediction provenance. The tool's own eta gate decides nothing here."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(dataset))
    pred = ctx.stage_dir / f"{name}.csv"
    prov = po.write_predictions_csv(pred, "tree", rows, onnx=Path(graph), model_sha256=po.sha256_file(Path(graph)),
                                    train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", dataset, "--hier", hier, "--predictions", pred, "--out", prefix,
                   "--split-name", name], log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = list(csv.DictReader(f))
    return {"pred": {int(r["view_id"]): float(r["pred_cost"]) for r in views},
            "sah": {int(r["view_id"]): float(r["sah_cost_rebuilt"]) for r in views},
            "degenerate": sum(int(r["degenerate"]) > 0 for r in views),
            "provenance": prov.__dict__}


# -- stages -----------------------------------------------------------------------------

def datasets() -> Stage:
    """nosp_datagen per mesh, on the fixed-radius orbit (idea 60's and 59's setting), cached by parameters."""
    def fn(ctx: Context):
        if ctx.dataset_override is not None:
            raise fc.StepFailed("--dataset does not apply: this flow needs one dataset per mesh")
        p = ctx.p
        out: Dict[str, str] = {}
        for mesh in MESHES:
            tag = f"{mesh}_v{p['views']}_r{p['rays']}_seed{p['datagen_seed']}_fixed"
            log_dir = ctx.stage_dir / mesh
            log_dir.mkdir(parents=True, exist_ok=True)
            path = fc.ensure_dataset(S.CACHE / f"{tag}.nospds", views=int(p["views"]), radius_scales=None,
                                     rays=int(p["rays"]), seed=int(p["datagen_seed"]), log_dir=log_dir,
                                     extra_args=mesh_args(mesh))
            _provenance(path)
            out[mesh] = str(path)
        return {"datasets": out}
    return Stage("datasets", fn, "nosp_datagen per mesh: 1024 views x 64 rays, fixed radius (cached)")


def poses() -> Stage:
    """The view directions. Assumes the dump lists the dataset's views in the same order: the flow checks the
    count, not the order (see README, what it does not say)."""
    def fn(ctx: Context):
        exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
        views = int(ctx.p["views"])
        out: Dict[str, str] = {}
        for mesh in MESHES:
            if int(_provenance(Path(ctx.out["datasets"][mesh]))["record_count"]) != views:
                raise fc.StepFailed(f"{mesh}: the dataset does not hold {views} views")
            path = ctx.stage_dir / f"{mesh}_poses.csv"
            fc.run([exe, "--dump-poses", path, *mesh_args(mesh), "--views", str(views),
                    "--seed", str(ctx.p["datagen_seed"])], log=ctx.stage_dir / f"{mesh}_dump_poses.log")
            if not path.is_file():
                raise fc.StepFailed(f"nosp_datagen wrote no pose list at {path}")
            count = len(C.read_poses(path).view_ids)
            if count != views:
                raise fc.StepFailed(f"{mesh}: pose list has {count} poses, expected {views}")
            out[mesh] = str(path)
        return {"poses": out}
    return Stage("poses", fn, "nosp_datagen --dump-poses per mesh: the view directions that cut the 96 cells")


def labels() -> Stage:
    """Idea 09's label trees on the poses of each dataset, by the tool that owns them."""
    def fn(ctx: Context):
        exe = S.require_binary(O.AXIS_LABELS, "recursive-node-wise-predictor")
        out: Dict[str, str] = {}
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            prov = _provenance(ds)
            hier = ctx.stage_dir / f"{mesh}_trees.hier"
            fc.run([exe, *mesh_args(mesh), "--out", hier, "--views", str(int(prov["record_count"])),
                    "--rays", str(prov["ray_grid"]), "--seed", str(ctx.p["datagen_seed"]),
                    "--max-depth", str(CFG["labels_max_depth"]), "--dataset", ds],
                   log=ctx.stage_dir / f"{mesh}_hier_datagen.log")
            out[mesh] = str(hier)
        return {"hier": out}
    return Stage("labels", fn, "nosp_hier_datagen per mesh: idea 09's label trees, on the dataset's poses")


def train() -> Stage:
    """Idea 09's recipe, unchanged, by its own script, per mesh and seed. The dataset's fingerprint is stamped
    afterwards, because this flow refuses to score a model not tied to its dataset."""
    def fn(ctx: Context):
        try:
            import onnx  # noqa: F401
            import onnxruntime  # noqa: F401
            import torch  # noqa: F401
        except ImportError as exc:
            raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")
        from onnx_provenance import provenance_for_dataset, stamp_onnx

        models: Dict[str, Dict[str, str]] = {}
        splits: Dict[str, Dict[str, List[int]]] = {}
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            prov = _provenance(ds)
            hier = ctx.out["hier"][mesh]
            hier_sha = po.sha256_file(Path(hier))
            models[mesh] = {}
            split = None
            for seed in ctx.p["seeds"]:
                out_dir = ctx.stage_dir / mesh / f"seed{seed}"
                fc.run([fc.PY, fc.TRAINING / "train_recursive_predictor.py", "--hier", hier, "--mesh", str(prov["mesh_path"]),
                        "--out-dir", out_dir, "--seed", str(seed), "--epochs", str(ctx.p["epochs"]),
                        "--views-holdout", str(ctx.p["views_holdout"]), "--device", "cpu"],
                       log=ctx.stage_dir / f"{mesh}_train_seed{seed}.log")
                run = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
                if run["hier_sha256"] != hier_sha:
                    raise fc.StepFailed(f"{mesh} seed {seed} did not train on {hier}")
                if int(run["split_seed"]) != int(CFG["split_seed"]):
                    raise fc.StepFailed(f"the trainer's split seed is {run['split_seed']}; configs/tree.json records {CFG['split_seed']}")
                this = {"train": [int(v) for v in run["train_view_indices"]],
                        "heldout": [int(v) for v in run["holdout_view_indices"]]}
                if len(this["heldout"]) != int(ctx.p["views_holdout"]):
                    raise fc.StepFailed(f"{mesh} seed {seed}: {len(this['heldout'])} held-out views, expected {ctx.p['views_holdout']}")
                if split is not None and this != split:
                    raise fc.StepFailed(f"{mesh} seed {seed} split the views differently from the seed before it")
                split = this
                metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
                ctx.metrics[f"holdout_axis_accuracy_{mesh}_seed{seed}"] = round(float(metrics["best_holdout_axis_accuracy"]), 5)
                graph = out_dir / "model.onnx"
                stamp_onnx(graph, provenance_for_dataset(ds))
                models[mesh][str(seed)] = str(graph)
            splits[mesh] = split
        return {"models": models, "split": splits}
    return Stage("train", fn, "train_recursive_predictor.py per mesh and seed: idea 09's recipe, on the training views")


def rollouts() -> Stage:
    """The depth-2 tree of every view, per mesh and seed, by idea 60's rollout on the deployed graph."""
    def fn(ctx: Context):
        out: Dict[str, Dict[str, Dict[str, Dict[int, Tuple[O.Tree, object]]]]] = {}
        for mesh in MESHES:
            ds = Path(ctx.out["datasets"][mesh])
            walk = O.tree_walker(_walk_exe(), ds, ctx.stage_dir / mesh / "walks")
            dataset_sha = po.sha256_file(ds)
            split = ctx.out["split"][mesh]
            out[mesh] = {}
            for seed, graph in ctx.out["models"][mesh].items():
                if po.train_dataset_sha(Path(graph)) != dataset_sha:
                    raise fc.StepFailed(f"{graph} is not bound to {ds}")
                step = TR.StepSession(Path(graph))
                out[mesh][seed] = {
                    "train": TR.rollout(split["train"], step, LEVELS, walk, f"{mesh}_seed{seed}_train"),
                    "heldout": TR.rollout(split["heldout"], step, LEVELS, walk, f"{mesh}_seed{seed}_heldout")}
        path = ctx.stage_dir / "trees.pkl"
        with open(path, "wb") as f:
            pickle.dump(out, f)
        return {"trees": str(path)}
    return Stage("rollouts", fn, "autoregressive depth-2 trees of the deployed graph, on training and held-out views")


def table() -> Stage:
    """Per mesh and seed: the distinct depth-2 trees of the training views in each cell, each cross-scored on
    that cell's training views (one nosp_pred_eval call per candidate rank). Each cell keeps the candidate with
    the lowest pooled pred_cost; a tie keeps the lower index. A cell with no candidate takes the nearest one's."""
    def fn(ctx: Context):
        trees = _load_trees(ctx)
        count = T.FACES * CELLS_PER_SIDE * CELLS_PER_SIDE
        centers = T.cell_centers(CELLS_PER_SIDE)
        out: Dict[str, Dict[str, Dict[str, Any]]] = {}
        provenance: List[Dict[str, Any]] = []
        for mesh in MESHES:
            ds, hier = ctx.out["datasets"][mesh], ctx.out["hier"][mesh]
            cells = _cells(ctx, mesh)
            split = ctx.out["split"][mesh]
            by_cell: Dict[int, List[int]] = {}
            for view in split["train"]:
                by_cell.setdefault(int(cells[view]), []).append(int(view))
            out[mesh] = {}
            for seed in (str(s) for s in ctx.p["seeds"]):
                by_view = trees[mesh][seed]["train"]
                cands: Dict[int, List[O.Tree]] = {}
                keys: Dict[int, set] = {}
                for view in sorted(split["train"]):
                    tree = O.effective(by_view[view][0])
                    if not tree.splits:
                        continue  # an empty tree is not a candidate
                    cell = int(cells[view])
                    seen = keys.setdefault(cell, set())
                    if _key(tree) not in seen:
                        seen.add(_key(tree))
                        cands.setdefault(cell, []).append(tree)
                pooled = {cell: np.zeros(len(lst)) for cell, lst in cands.items()}
                width = max((len(lst) for lst in cands.values()), default=0)
                graph = ctx.out["models"][mesh][seed]
                for rank in range(width):
                    assign: Dict[int, O.Tree] = {}
                    for cell, lst in cands.items():
                        if rank < len(lst):
                            for view in by_cell.get(cell, []):
                                assign[view] = replace(lst[rank], view=view)
                    name = f"{mesh}_seed{seed}_cand{rank}"
                    res = _score(ctx, name, O.rows_of(assign.values()), graph, ds, hier)
                    _same_views(res["pred"], list(assign), name)
                    provenance.append(res["provenance"])
                    for view in assign:
                        pooled[int(cells[view])][rank] += res["pred"][view]
                chosen: List[Optional[O.Tree]] = [None] * count
                for cell, lst in cands.items():
                    chosen[cell] = lst[M.best_index(pooled[cell])]
                filled = np.array([tree is not None for tree in chosen], bool)
                if not filled.any():
                    raise Incomplete(f"{mesh} seed {seed}: the model produced no split on any training view, "
                                     "so there is no tree to store")
                source = M.nearest_source(centers, filled)
                out[mesh][seed] = {
                    "tree_for_cell": [chosen[int(source[c])] for c in range(count)],
                    "filled_cells": int(filled.sum()), "empty_cells": int(count - filled.sum()),
                    "candidates": int(sum(len(lst) for lst in cands.values()))}
        path = ctx.stage_dir / "table.pkl"
        with open(path, "wb") as f:
            pickle.dump(out, f)
        return {"table": str(path), "prediction_provenance": provenance}
    return Stage("table", fn, "per cell, the candidate trees of the training views, cross-scored; lowest pooled cost kept")


def score() -> Stage:
    """Held-out views copy their cell's tree and are scored by nosp_pred_eval; the model's own trees too."""
    def fn(ctx: Context):
        trees = _load_trees(ctx)
        with open(ctx.out["table"], "rb") as f:
            table = pickle.load(f)
        provenance = list(ctx.out["prediction_provenance"])
        results: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for mesh in MESHES:
            ds, hier = ctx.out["datasets"][mesh], ctx.out["hier"][mesh]
            cells = _cells(ctx, mesh)
            heldout = ctx.out["split"][mesh]["heldout"]
            results[mesh] = {}
            for seed in (str(s) for s in ctx.p["seeds"]):
                graph = ctx.out["models"][mesh][seed]
                info = table[mesh][seed]
                merged_rows = [replace(info["tree_for_cell"][int(cells[view])], view=int(view)) for view in heldout]
                merged = _score(ctx, f"{mesh}_seed{seed}_merged", O.rows_of(merged_rows), graph, ds, hier)
                _same_views(merged["pred"], heldout, f"{mesh} seed {seed} merged")
                by_view = trees[mesh][seed]["heldout"]
                own = _score(ctx, f"{mesh}_seed{seed}_own", O.rows_of(O.effective(by_view[v][0]) for v in heldout),
                             graph, ds, hier)
                _same_views(own["pred"], heldout, f"{mesh} seed {seed} own")
                if merged["sah"] != own["sah"]:
                    raise fc.StepFailed(f"{mesh} seed {seed}: the two arms were not scored against the same SAH trees")
                provenance += [merged["provenance"], own["provenance"]]
                results[mesh][seed] = {
                    "merged": {str(v): c for v, c in merged["pred"].items()},
                    "own": {str(v): c for v, c in own["pred"].items()},
                    "sah": {str(v): c for v, c in merged["sah"].items()},
                    "degenerate_merged": merged["degenerate"], "degenerate_own": own["degenerate"],
                    "filled_cells": info["filled_cells"], "empty_cells": info["empty_cells"],
                    "candidates": info["candidates"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(results, indent=1), encoding="utf-8")
        return {"scores": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "held-out views copy their cell's tree; nosp_pred_eval tree mode on the same views and rays")


def summary() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        resamples, level = int(ctx.p["resamples"]), float(CFG["ci_level"])
        rows: List[Dict[str, Any]] = []
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "| mesh | seed | merged / SAH | model's own tree / SAH | merged / own | degenerate (merged / own) | "
                 "filled / empty cells | candidates | held-out views |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        pooled_lines: List[str] = []
        for mesh in MESHES:
            cells_of = _cells(ctx, mesh)
            cost_parts, sah_parts, cell_parts = [], [], []
            for seed in (str(s) for s in ctx.p["seeds"]):
                s = scores[mesh][seed]
                views = sorted(int(v) for v in s["merged"])
                merged = np.array([s["merged"][str(v)] for v in views], np.float64)
                own = np.array([s["own"][str(v)] for v in views], np.float64)
                sah = np.array([s["sah"][str(v)] for v in views], np.float64)
                cells = cells_of[np.array(views, np.int64)]
                cost_parts.append(merged)
                sah_parts.append(sah)
                cell_parts.append(cells)
                r_merged, r_own = M.pooled_ratio(merged, sah), M.pooled_ratio(own, sah)
                ctx.metrics[f"merged_vs_sah_{mesh}_seed{seed}"] = round(r_merged, 5)
                ctx.metrics[f"own_vs_sah_{mesh}_seed{seed}"] = round(r_own, 5)
                lines.append(f"| {mesh} | {seed} | {r_merged:.5f} | {r_own:.5f} | {M.pooled_ratio(merged, own):.5f} | "
                             f"{s['degenerate_merged']} / {s['degenerate_own']} | {s['filled_cells']} / {s['empty_cells']} | "
                             f"{s['candidates']} | {len(views)} |")
            cost, sah, cells = np.concatenate(cost_parts), np.concatenate(sah_parts), np.concatenate(cell_parts)
            draws = M.split_cell_draws(len(np.unique(cells)), resamples, int(CFG["bootstrap_seed"]))
            ci = M.cell_cluster_ci(cost, sah, cells, draws, level)
            rows.append({"unit": mesh, "ratio_vs_sah": ci.ratio, "ratio_vs_sah_ci_upper": ci.high})
            ctx.metrics[f"ratio_vs_sah_{mesh}"] = round(ci.ratio, 5)
            ctx.metrics[f"ratio_vs_sah_ci_upper_{mesh}"] = round(ci.high, 5)
            pooled_lines.append(f"| {mesh} | {ci.ratio:.5f} [{ci.low:.5f}, {ci.high:.5f}] | "
                                f"{'pass' if ci.ratio < 1.0 and ci.high < 1.0 else 'fail'} |")
        result = GATE_SPEC.evaluate(rows, expected=len(MESHES))
        lines += ["", f"**Verdict: {result.verdict} - {result.passed}/{result.total} meshes pass**", "",
                  "| mesh | merged / SAH, pooled over seeds [95 % cell-cluster CI] | gate |", "|---|---:|---|", *pooled_lines, "",
                  f"seeds: {ctx.p['seeds']}, held-out views per seed: {ctx.p['views_holdout']}, tree levels: {LEVELS}, "
                  f"cells: {T.FACES * CELLS_PER_SIDE ** 2}.", "",
                  "Only the gate column decides. Per-seed and model-only ratios are reported, not gated.", "",
                  "## What this does not say", "",
                  "- Costs are counted by nosp_pred_eval, not timed.",
                  "- The 96 cells are cut from view directions; the table cannot choose a tree per view.",
                  "- Candidates come from the training views only; held-out views are never in a fit.",
                  "- SAH is the tree the tool rebuilds, and it is outside the candidate set (no empty trees).",
                  "- A degenerate view has a split refused by the tool: SAH from that node down.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter, so that editing it re-runs the flow.
        common=dict(datagen_seed=CFG["datagen_seed"], config=CFG),
        full=dict(views=CFG["views"], rays=CFG["rays"], seeds=CFG["seeds"], epochs=CFG["epochs"],
                  views_holdout=CFG["views_holdout"], resamples=CFG["bootstrap_resamples"]),
        quick=dict(views=30, rays=16, seeds=[1337, 7], epochs=40, views_holdout=6, resamples=200),
    ),
    stages=[datasets(), poses(), labels(), train(), rollouts(), table(), score(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
