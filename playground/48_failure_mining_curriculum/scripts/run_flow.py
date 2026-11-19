"""
Idea 48 - failure mining curriculum, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_failure_mining_curriculum.md

Idea 09's recipe, retrained with more weight on the training views a model handles worst. Hardness is
measured out of fold inside the training set, so no held-out view influences training. Both arms are
scored by nosp_pred_eval tree mode on the same held-out views and rays, at the same depth, with SAH
below the predicted levels:

    control     idea 09's recipe, unchanged, by its own script (the gate's baseline)
    curriculum  the same recipe and seed with capped per-view weights (the gate's arm)

Every number is measured (rule 9). nosp_pred_eval also traces the SAH tree of every view, so each arm's
cost against SAH is in the report and the verdict: the gate compares against the control only, and
passing it does not mean beating SAH.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, Mapping, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: that folder holds a run_flow.py too, and this idea's own must win.
_idea_47 = _playground / "47_hybrid_global_local_split" / "scripts"
if str(_idea_47) not in sys.path:
    sys.path.append(str(_idea_47))

import flow_common as fc  # type: ignore # noqa: E402
import mine_hardness as M  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_hybrid as H  # type: ignore # noqa: E402  (idea 47: the walk, the rollout and the rows, called unchanged)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

try:
    import train_weighted as T  # noqa: E402
except ImportError:  # no torch: the flow's train stages turn this into Incomplete
    T = None

CFG = M.load_config()

GATE = ("for every seed: pooled curriculum cost / pooled control cost on the held-out views <= 0.99, "
        "and pooled worst-decile curriculum cost / pooled worst-decile control cost <= 0.97")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_control", "<=", CFG.max_ratio_vs_control),
              Criterion("worst_decile_ratio", "<=", CFG.max_worst_decile_ratio)),
    quantifier_phrase="for every seed:",
    min_units=3, baseline="idea 09's recipe with uniform weights", baseline_nested=False,
    model_scored=True, min_seeds_full=3,
    notes="pooled nosp_pred_eval pred_cost over the held-out views, and over the control's costliest decile of them; "
          "the curriculum's model is its own, so the baseline is not one of its choices; "
          "thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights

# The flow hash covers only this idea's scripts/ and _shared/*.py, and import_scan does not follow
# imports through another idea's folder. This file reaches the flow that way, so Params carries its
# sha256 and a change re-runs the flow.
PINNED = ("playground/47_hybrid_global_local_split/scripts/train_hybrid.py",)


def pinned_sha256() -> Dict[str, str]:
    root = _playground.parent
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in PINNED}


# -- helpers --------------------------------------------------------------------------

def _walk_exe() -> Path:
    return S.require_binary(H.TREE_TOOL, "recursive-node-wise-with-view-selection")


def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], graph: str) -> Tuple[Dict[int, Dict], Dict]:
    """Fingerprinted tree CSV -> nosp_pred_eval. Returns ({view: its measured row}, provenance). The
    tool's own eta gate decides nothing here, so no --required-eta is passed."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(ctx.out["dataset"]))
    pred = ctx.stage_dir / f"{name}.csv"
    prov = po.write_predictions_csv(pred, "tree", rows, onnx=Path(graph), model_sha256=po.sha256_file(Path(graph)),
                                    train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ctx.out["dataset"], "--hier", ctx.out["hier"], "--predictions", pred, "--out", prefix,
                   "--split-name", name], log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = {int(r["view_id"]): {"cost": float(r["pred_cost"]), "sah": float(r["sah_cost_rebuilt"]),
                                     "label": float(r["opt_cost"]), "degenerate": int(r["degenerate"])}
                 for r in csv.DictReader(f)}
    return views, prov.__dict__


def _same_views(got: Mapping[int, object], views: Sequence[int], name: str) -> None:
    if set(got) != {int(v) for v in views}:
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ {int(v) for v in views})[:8]}")


def _rollout_rows(ctx: Context, graph: str, views: Sequence[int], tag: str):
    """The deployed graph's trees on `views`, autoregressively, refused unless it is tied to the dataset."""
    if po.train_dataset_sha(Path(graph)) != po.sha256_file(Path(ctx.out["dataset"])):
        raise fc.StepFailed(f"{graph} is not bound to {ctx.out['dataset']}")
    walk = H.tree_walker(_walk_exe(), Path(ctx.out["dataset"]), ctx.stage_dir / "walks")
    return H.rows_of(H.rollout(views, H.model_chooser(H.StepSession(Path(graph))), CFG.levels, walk, tag))


def _stamp(graph: Path, ctx: Context) -> None:
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    stamp_onnx(graph, provenance_for_dataset(ctx.out["dataset"]))


def _require_training() -> None:
    try:
        import onnx  # noqa: F401
        import onnxruntime  # noqa: F401
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")
    if T is None:
        raise Incomplete("train_weighted.py could not be imported in the flow interpreter; nothing to train")


def column(views: Mapping[str, Mapping[str, float]], key: str) -> Dict[int, float]:
    return {int(v): float(row[key]) for v, row in views.items()}


# -- stages -----------------------------------------------------------------------------

def labels() -> Stage:
    """Idea 09's label trees, on the poses of the dataset nosp_pred_eval scores against. The tool is
    given that dataset and checks its poses against the orbit it labels."""
    def fn(ctx: Context):
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        hier = ctx.stage_dir / "trees.hier"
        fc.run([S.require_binary(H.AXIS_LABELS, "recursive-node-wise-predictor"), "--mesh", prov["mesh_path"], "--out", hier,
                "--views", str(int(prov["record_count"])), "--rays", str(prov["ray_grid"]), "--seed", str(ctx.p["datagen_seed"]),
                "--max-depth", str(CFG.label_depth), "--dataset", ds], log=ctx.stage_dir / "hier_datagen.log")
        return {"hier": str(hier), "mesh": str(prov["mesh_path"])}
    return Stage("labels", fn, "nosp_hier_datagen: idea 09's label trees, on the dataset's poses")


def train_control() -> Stage:
    """Idea 09's recipe, unchanged, by its own script, per seed. The dataset's fingerprint is stamped
    afterwards, because this flow refuses to score a model not tied to its dataset. The script fixes
    the split, so this stage is where the held-out views get their names."""
    def fn(ctx: Context):
        _require_training()
        models: Dict[str, str] = {}
        split = None
        hier_sha = po.sha256_file(Path(ctx.out["hier"]))
        for seed in ctx.p["seeds"]:
            out_dir = ctx.stage_dir / f"seed{seed}"
            fc.run([fc.PY, fc.TRAINING / "train_recursive_predictor.py", "--hier", ctx.out["hier"], "--mesh", ctx.out["mesh"],
                    "--out-dir", out_dir, "--seed", str(seed), "--epochs", str(ctx.p["epochs"]),
                    "--views-holdout", str(ctx.p["views_holdout"]), "--device", "cpu"], log=ctx.stage_dir / f"train_seed{seed}.log")
            run = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
            if run["hier_sha256"] != hier_sha:
                raise fc.StepFailed(f"seed {seed} did not train on {ctx.out['hier']}")
            if int(run["split_seed"]) != CFG.split_seed:
                raise fc.StepFailed(f"the trainer's split seed is {run['split_seed']}; configs/curriculum.json records {CFG.split_seed}")
            this_split = (run["train_view_indices"], run["holdout_view_indices"])
            if split is not None and this_split != split:
                raise fc.StepFailed(f"seed {seed} split the views differently from the seed before it")
            split = this_split
            metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
            ctx.metrics[f"control_holdout_axis_accuracy_seed{seed}"] = round(float(metrics["best_holdout_axis_accuracy"]), 5)
            graph = out_dir / "model.onnx"
            _stamp(graph, ctx)
            models[str(seed)] = str(graph)
        return {"control_models": models, "train_views": split[0], "heldout": split[1]}
    return Stage("train_control", fn, "train_recursive_predictor.py per seed: idea 09's recipe on the training views")


def mine() -> Stage:
    """Plan Stage 2 Item 1: k-fold, out-of-fold hardness per seed. Each fold's model is the recipe at
    uniform weights on the other folds, and it is scored on its own fold by the tool that scores the
    arms. The batches hold training views only, so no fold can read a held-out view."""
    def fn(ctx: Context):
        _require_training()
        train_views = [int(v) for v in ctx.out["train_views"]]
        batches = T.load_batches(Path(ctx.out["hier"]), Path(ctx.out["mesh"]), train_views)
        mined: Dict[str, Dict] = {}
        provenance = []
        for seed in (int(s) for s in ctx.p["seeds"]):
            def fold_cost(fit, fold, index, seed=seed):
                tag = f"seed{seed}_fold{index}"
                graph = ctx.stage_dir / tag / "model.onnx"
                _, info = T.train({v: batches[v] for v in fit}, {v: 1.0 for v in fit}, seed=seed, epochs=ctx.p["epochs"], out_path=graph)
                _stamp(graph, ctx)
                print(f"seed {seed} fold {index}: trained on {len(fit)} views, loss {info['first_loss']:.4f} -> {info['final_loss']:.4f}", flush=True)
                views, prov = _score(ctx, tag, _rollout_rows(ctx, str(graph), fold, tag), str(graph))
                _same_views(views, fold, tag)
                provenance.append(prov)
                return {v: (row["cost"], row["label"]) for v, row in views.items()}

            hardness = M.out_of_fold_hardness(train_views, CFG.folds, seed, heldout=ctx.out["heldout"], fold_cost=fold_cost)
            weights = M.weights(hardness, CFG.weight_cap)
            ordered = sorted(train_views)
            mined[str(seed)] = {"views": ordered, "hardness": hardness.tolist(), "weights": weights.tolist()}
            ctx.metrics[f"hardness_max_seed{seed}"] = round(float(hardness.max()), 5)
            ctx.metrics[f"weight_max_seed{seed}"] = round(float(weights.max()), 5)
            ctx.metrics[f"weight_zero_views_seed{seed}"] = float(np.count_nonzero(weights == 0.0))
        path = ctx.stage_dir / "hardness.json"
        path.write_text(json.dumps(mined), encoding="utf-8")
        return {"mined": str(path), "fold_provenance": provenance}
    return Stage("mine", fn, f"{CFG.folds}-fold out-of-fold model cost / label-tree cost on the training views, per seed; capped weights")


def train_curriculum() -> Stage:
    """Plan Stage 2 Item 2: the recipe with the mined weights, on the control's training views and
    seeds, so the two arms start from the same weights. The held-out batches are loaded after training,
    for the recipe's accuracy line only."""
    def fn(ctx: Context):
        _require_training()
        mined = json.loads(Path(ctx.out["mined"]).read_text(encoding="utf-8"))
        batches = T.load_batches(Path(ctx.out["hier"]), Path(ctx.out["mesh"]), ctx.out["train_views"])
        heldout_batches = None
        models: Dict[str, str] = {}
        for seed in (str(s) for s in ctx.p["seeds"]):
            one = mined[seed]
            graph = ctx.stage_dir / f"seed{seed}" / "model.onnx"
            model, info = T.train(batches, dict(zip(one["views"], one["weights"])), seed=int(seed), epochs=ctx.p["epochs"], out_path=graph)
            _stamp(graph, ctx)
            if heldout_batches is None:
                heldout_batches = T.load_batches(Path(ctx.out["hier"]), Path(ctx.out["mesh"]), ctx.out["heldout"])
            ctx.metrics[f"curriculum_holdout_axis_accuracy_seed{seed}"] = round(T.heldout_axis_accuracy(model, heldout_batches), 5)
            print(f"seed {seed} curriculum: loss {info['first_loss']:.4f} -> {info['final_loss']:.4f}", flush=True)
            models[str(seed)] = str(graph)
        return {"curriculum_models": models}
    return Stage("train_curriculum", fn, "the recipe with capped per-view weights, same seeds and training views as the control")


def rollouts() -> Stage:
    """Both arms' depth-2 trees on the held-out views: the deployed graphs, autoregressively."""
    def fn(ctx: Context):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                             "cannot be run (rule 9: no stand-in predictions)")
        heldout = ctx.out["heldout"]
        trees: Dict[str, Dict] = {}
        for seed in (str(s) for s in ctx.p["seeds"]):
            trees[seed] = {"control": _rollout_rows(ctx, ctx.out["control_models"][seed], heldout, f"seed{seed}_control"),
                           "curriculum": _rollout_rows(ctx, ctx.out["curriculum_models"][seed], heldout, f"seed{seed}_curriculum")}
        path = ctx.stage_dir / "trees.json"
        path.write_text(json.dumps(trees), encoding="utf-8")
        return {"trees": str(path)}
    return Stage("rollouts", fn, "control and curriculum: depth-2 trees of every held-out view")


def score_arms() -> Stage:
    """Plan Stage 2 Item 3 and Stage 3 Item 4: one tool, the same views and rays, Ct and Ci from the
    dataset. Each seed's arms must have traced the same SAH tree on every view."""
    def fn(ctx: Context):
        trees = json.loads(Path(ctx.out["trees"]).read_text(encoding="utf-8"))
        heldout = ctx.out["heldout"]
        scored: Dict[str, Dict] = {}
        provenance = list(ctx.out["fold_provenance"])
        for seed in (str(s) for s in ctx.p["seeds"]):
            graphs = {"control": ctx.out["control_models"][seed], "curriculum": ctx.out["curriculum_models"][seed]}
            scored[seed] = {}
            first = None
            for arm in M.ARMS:
                views, prov = _score(ctx, f"seed{seed}_{arm}", trees[seed][arm], graphs[arm])
                _same_views(views, heldout, f"seed {seed} {arm}")
                provenance.append(prov)
                first = first or views
                for view, row in views.items():
                    if row["sah"] != first[view]["sah"]:
                        raise fc.StepFailed(f"seed {seed} {arm} view {view}: SAH {row['sah']} but {first[view]['sah']} "
                                            "for the arm before it: the arms did not trace the same rays")
                scored[seed][arm] = {str(v): row for v, row in views.items()}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(scored), encoding="utf-8")
        return {"arms": str(path), "prediction_provenance": provenance}
    return Stage("score_arms", fn, "both arms: nosp_pred_eval tree mode on the same views and rays, trees built and traced whole")


def parity() -> Stage:
    """Plan Stage 3 Item 4: every arm's built trees against an all-triangles loop on a ray sample, by
    idea 38's tool (BruteForceIndex has no ray API), and each walked tree's leaves holding the root's
    triangles. A mismatch: ERROR."""
    def fn(ctx: Context):
        exe = _walk_exe()
        walk = H.tree_walker(exe, Path(ctx.out["dataset"]), ctx.stage_dir / "walks")
        trees = json.loads(Path(ctx.out["trees"]).read_text(encoding="utf-8"))
        rays = hits = mismatches = 0
        for seed in (str(s) for s in ctx.p["seeds"]):
            for arm in M.ARMS:
                name = f"seed{seed}_{arm}"
                csv_path = ctx.stage_dir / f"{name}.csv"
                H.write_rows(csv_path, trees[seed][arm])
                proc = fc.run([exe, "parity", "--dataset", ctx.out["dataset"], "--rows", csv_path, "--max-views", str(ctx.p["parity_views"]),
                               "--samples", str(ctx.p["parity_samples"])], log=ctx.stage_dir / f"{name}.log")
                fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
                rays += int(fields["rays"])
                hits += int(fields["hits"])
                mismatches += int(fields["mismatches"])
                for view, records in walk(trees[seed][arm], ctx.out["heldout"], name).items():
                    if not H.leaves_cover_root(records):
                        raise fc.StepFailed(f"{name} view {view}: the leaves do not hold the root's triangles")
        if not hits:
            raise fc.StepFailed("the parity sample hit no triangle, so it checked nothing")
        ctx.metrics["parity_rays"] = float(rays)
        ctx.metrics["parity_hits"] = float(hits)
        ctx.metrics["parity_mismatches"] = float(mismatches)  # any mismatch has already ended the flow
        return {}
    return Stage("parity", fn, "both arms' built trees vs an all-triangles loop on a ray sample; triangles conserved")


def summary() -> Stage:
    def fn(ctx: Context):
        scored = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        mined = json.loads(Path(ctx.out["mined"]).read_text(encoding="utf-8"))
        rows, table, sah_table, mine_table, sah_notes = [], [], [], [], []
        decile_size = 0
        for seed in (str(s) for s in ctx.p["seeds"]):
            arms = scored[seed]
            control, curriculum = column(arms["control"], "cost"), column(arms["curriculum"], "cost")
            sah = column(arms["control"], "sah")
            everything = sorted(control)
            decile = M.worst_decile(control, CFG.worst_decile_fraction)
            own = M.worst_decile(curriculum, CFG.worst_decile_fraction)
            decile_size = len(decile)
            ratio = M.pooled_ratio_on(curriculum, control, everything)
            tail = M.pooled_ratio_on(curriculum, control, decile)
            own_tail = sum(curriculum[v] for v in own) / sum(control[v] for v in decile)
            rows.append({"unit": f"seed {seed}", "ratio_vs_control": ratio, "worst_decile_ratio": tail})
            vs_sah = {"curriculum": M.pooled_ratio_on(curriculum, sah, everything), "control": M.pooled_ratio_on(control, sah, everything)}
            tail_sah = {"curriculum": M.pooled_ratio_on(curriculum, sah, decile), "control": M.pooled_ratio_on(control, sah, decile)}
            better = sum(curriculum[v] < control[v] for v in everything)
            ctx.metrics[f"ratio_vs_control_seed{seed}"] = round(ratio, 5)
            ctx.metrics[f"worst_decile_ratio_seed{seed}"] = round(tail, 5)
            ctx.metrics[f"each_arms_own_worst_decile_ratio_seed{seed}"] = round(own_tail, 5)
            ctx.metrics[f"curriculum_vs_sah_seed{seed}"] = round(vs_sah["curriculum"], 5)
            ctx.metrics[f"control_vs_sah_seed{seed}"] = round(vs_sah["control"], 5)
            ctx.metrics[f"curriculum_vs_sah_worst_decile_seed{seed}"] = round(tail_sah["curriculum"], 5)
            ctx.metrics[f"control_vs_sah_worst_decile_seed{seed}"] = round(tail_sah["control"], 5)
            ctx.metrics[f"views_improved_seed{seed}"] = float(better)
            degenerate = " / ".join(str(sum(int(r["degenerate"]) > 0 for r in arms[a].values())) for a in M.ARMS)
            table.append(f"| {seed} | {ratio:.5f} | {tail:.5f} | {own_tail:.5f} | {better} / {len(everything)} | {degenerate} |")
            sah_table.append(f"| {seed} | {vs_sah['curriculum']:.5f} | {vs_sah['control']:.5f} | "
                             f"{tail_sah['curriculum']:.5f} | {tail_sah['control']:.5f} |")
            sah_notes.append(f"seed {seed} curriculum {vs_sah['curriculum']:.4f}, control {vs_sah['control']:.4f}")
            hardness, weight = np.array(mined[seed]["hardness"]), np.array(mined[seed]["weights"])
            at_cap = int(np.count_nonzero(weight >= CFG.weight_cap))
            mine_table.append(f"| {seed} | {hardness.min():.4f} | {np.median(hardness):.4f} | {hardness.max():.4f} | "
                              f"{weight.min():.3f} | {weight.max():.3f} | {int(np.count_nonzero(weight == 0.0))} | {at_cap} |")
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["seeds"]))
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"held-out views: {len(ctx.out['heldout'])} (worst decile: {decile_size}), predicted levels: {CFG.levels}  ",
                 f"training views: {len(ctx.out['train_views'])}, folds: {CFG.folds}, weight cap: {CFG.weight_cap}  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 "| seed | curriculum / control (GATE) | worst decile, curriculum / control (GATE) | each arm's own worst decile | "
                 "views improved | degenerate views (control / curriculum) |",
                 "|---:|---:|---:|---:|---:|---:|", *table, "",
                 "The gate's decile is the control's costliest views. That selection favours the curriculum, because a view is "
                 "partly in it by the control's bad luck on that view, and the control's bad luck does not repeat. Each arm's own "
                 "worst decile compares the two tails with no such favour; it is reported and decides nothing. The decile is "
                 "ranked by absolute cost, as the plan says, not by cost against the label tree.", "",
                 "## Against SAH (reported, not gated)", "",
                 "| seed | curriculum / SAH | control / SAH | worst decile, curriculum / SAH | worst decile, control / SAH |",
                 "|---:|---:|---:|---:|---:|", *sah_table, "",
                 "**The gate does not compare against SAH**, so a PASS with curriculum / SAH above 1.0 means the curriculum beat "
                 "idea 09's recipe and still cost more than a plain SAH tree. All costs here are nosp_pred_eval's: the predicted "
                 "levels, then SAH below them. Idea 09's own ratios come from nosp_recursive_eval, which stops at the predicted "
                 "levels, so they do not compare with these.", "",
                 "## Hardness and weights, on the training views", "",
                 "| seed | hardness min | median | max | weight min | weight max | views at weight 0 | views at the cap |",
                 "|---:|---:|---:|---:|---:|---:|---:|---:|", *mine_table, "",
                 "Hardness is the out-of-fold model cost / the label-tree cost, the labels at depth "
                 f"{CFG.label_depth} and the model at depth {CFG.levels}, with SAH below both. A weight is in proportion to hardness - 1 "
                 "and has mean 1. A degenerate view has a refused split, or none: SAH from that node down.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        note = f"cost / SAH (reported, not gated): {'; '.join(sah_notes)}; {PROVISIONAL}"
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and the pinned file are parameters so that editing either re-runs the flow.
        common=dict(shells=None, datagen_seed=1337, seeds=[1337, 7, 42], config=json.loads(M.CONFIG.read_text(encoding="utf-8")),
                    pinned_sha256=pinned_sha256()),
        # Views, rays, epochs and held-out views are the control's (idea 09).
        full=dict(views=240, rays=64, epochs=60, views_holdout=60, parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=4, views_holdout=6, parity_views=2, parity_samples=64),
    ),
    stages=[S.datagen(), labels(), train_control(), mine(), train_curriculum(), rollouts(), score_arms(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
