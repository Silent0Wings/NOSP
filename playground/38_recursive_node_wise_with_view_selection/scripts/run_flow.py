"""
Idea 38 - recursive node-wise with view selection, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_recursive_node_wise_with_view_selection.md

Pick one split family per view with a classifier, then run idea 09's recursive predictor
only inside it. Three arms, all rolled out autoregressively and all scored by nosp_pred_eval
tree mode on the same held-out views and rays:

    A0_axis             the axis-only recursive model (the control, trained here)
    A1_select_recurse   classifier, then that family's own recursive model (the gate's arm)
    A2_family_feature   classifier, then one shared model given the family as an input

Every number is measured (rule 9). Labels: greedy trees of one family, axis from
nosp_hier_datagen, the others from x38_family_tree (the labeler cannot restrict itself to one
non-axis family). Pre-check: the same trees built and traced whole by nosp_pred_eval.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import family_arms as A  # noqa: E402
import family_selector as FS  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_family_recursive as TR  # noqa: E402
from dataset_preprocessor import read_dataset  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG = A.load_config()

GATE = "for every seed: pooled A1 (select then recurse) cost / pooled A0 (axis-only recursive) cost on the held-out views <= 0.98"

# Nested: A1 may pick the axis family, whose model is A0's. The classifier can still lose
# to A0, but check_integrity flags the nesting for human review, and it should.
GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_axis_recursive", "<=", CFG.gate_max_ratio),),
    quantifier_phrase="for every seed:",
    min_units=3, model_scored=True, min_seeds_full=3, baseline_nested=True,
    baseline="axis-only recursive model scored by the same tool",
    notes="pooled nosp_pred_eval pred_cost over the held-out views, arm A1 / arm A0; "
          "thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights


# -- helpers --------------------------------------------------------------------------

def _records(ctx: Context):
    return read_dataset(Path(ctx.out["dataset"]))[1]


def _walker(ctx: Context) -> A.Walk:
    exe = S.require_binary(A.TREE_TOOL, "recursive-node-wise-with-view-selection")
    return A.tree_walker(exe, Path(ctx.out["dataset"]), ctx.stage_dir / "walks")


def _train_views(ctx: Context) -> List[int]:
    return A.split_views(ctx.out["view_count"], ctx.p["views_holdout"], CFG.split_seed)[0]


def _heldout_views(ctx: Context) -> List[int]:
    return A.split_views(ctx.out["view_count"], ctx.p["views_holdout"], CFG.split_seed)[1]


def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], hier: str, model_sha: str, onnx: str):
    """Fingerprinted tree CSV -> nosp_pred_eval. Returns (report json, {view: pred_cost}, provenance).
    The tool's own eta gate decides nothing here, so no --required-eta is passed."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(ctx.out["dataset"]))
    pred = ctx.stage_dir / f"{name}.csv"
    prov = po.write_predictions_csv(pred, "tree", rows, onnx=Path(onnx), model_sha256=model_sha,
                                    train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ctx.out["dataset"], "--hier", hier, "--predictions", pred, "--out", prefix,
                   "--split-name", name], log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    data = A.parse_eval_json(Path(str(prefix) + ".json").read_text(encoding="utf-8"))
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        costs = {int(r["view_id"]): float(r["pred_cost"]) for r in csv.DictReader(f)}
    return data, costs, prov


def _set_sha(paths: Sequence[str]) -> str:
    """One fingerprint for an arm made of several models: the sha256 of their sha256s."""
    return hashlib.sha256("".join(po.sha256_file(Path(p)) for p in paths).encode()).hexdigest()


# -- stages -----------------------------------------------------------------------------

def labels() -> Stage:
    """One .hier per family on the dataset's own poses. Each file is checked to hold only its family."""
    def fn(ctx: Context):
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        count = len(_records(ctx))
        axis_exe = S.require_binary(A.AXIS_LABELS, "multi-level-mixed-family-labels")
        tree_exe = S.require_binary(A.TREE_TOOL, "recursive-node-wise-with-view-selection")
        hiers: Dict[str, str] = {}
        for family in CFG.families:
            out = ctx.stage_dir / f"{family}.hier"
            if family == "axis":
                fc.run([axis_exe, "--mesh", prov["mesh_path"], "--out", out, "--views", str(count),
                        "--rays", str(prov["ray_grid"]), "--seed", str(ctx.p["datagen_seed"]),
                        "--max-depth", str(ctx.p["max_depth"]), "--families", "axis", "--dataset", ds],
                       log=ctx.stage_dir / "axis.log")
            else:
                fc.run([tree_exe, "label", "--dataset", ds, "--family", family, "--out", out,
                        "--max-depth", str(ctx.p["max_depth"])], log=ctx.stage_dir / f"{family}.log")
            A.label_rows(out, range(count), family, CFG.family_ids)
            hiers[family] = str(out)
        return {"hiers": hiers, "view_count": count}
    return Stage("labels", fn, "one single-family .hier per family: nosp_hier_datagen (axis), x38_family_tree (others)")


def precheck() -> Stage:
    """Rule 4: is there a per-view family choice worth learning? Each family's label tree is
    built and traced whole; the pooled gain is measured on training views only. The same
    costs give the classifier its labels. A quick run reports the gain and continues, since
    it has to prove the wiring of the stages after this one."""
    def fn(ctx: Context):
        views = list(range(ctx.out["view_count"]))
        train, heldout = _train_views(ctx), _heldout_views(ctx)
        costs: Dict[str, Dict[int, float]] = {}
        for family in CFG.families:
            rows, _ = A.label_rows(Path(ctx.out["hiers"][family]), views, family, CFG.family_ids)
            _, costs[family], _ = _score(ctx, f"label_{family}", rows, ctx.out["hiers"][family],
                                         f"label_{family}", "none")
        gain = A.oracle_gain_pct(costs, CFG.families, train)
        best = A.best_family_per_view(costs, CFG.families)
        shares = {f: sum(1 for v in train if best[v] == f) for f in CFG.families}
        lines = [f"# {ctx.idea.name} - pre-check ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"training views: {len(train)}  ", "",
                 "| family | pooled label cost / axis label cost | training views where it is cheapest |",
                 "|---|---:|---:|"]
        axis_total = sum(costs["axis"][v] for v in train)
        for f in CFG.families:
            lines.append(f"| {f} | {sum(costs[f][v] for v in train) / axis_total:.5f} | {shares[f]} |")
        lines += ["", f"**Pooled gain of the per-view best family over the axis label tree: {gain:.3f} % "
                      f"(required >= {CFG.precheck_min_gain_pct} %).**", ""]
        (ctx.stage_dir / "precheck.md").write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        ctx.metrics["precheck_oracle_gain_pct"] = round(gain, 4)
        for f in CFG.families:
            ctx.metrics[f"precheck_best_views_{f}"] = float(shares[f])
        if gain < CFG.precheck_min_gain_pct and ctx.p["precheck_stops"]:
            raise GateFailed(f"nothing to learn: label-tree oracle gain of per-view family choice {gain:.3f} % < "
                             f"{CFG.precheck_min_gain_pct} % on training views; {PROVISIONAL}",
                             {"precheck_oracle_gain_pct": round(gain, 4)})
        path = ctx.stage_dir / "label_costs.json"
        path.write_text(json.dumps({f: {str(v): c for v, c in costs[f].items()} for f in CFG.families}), encoding="utf-8")
        # Held-out views stay out of training: the classifier gets the training views' labels only.
        return {"label_costs": str(path), "train_best_family": {str(v): best[v] for v in train},
                "heldout_best_family": {str(v): best[v] for v in heldout}}
    return Stage("precheck", fn, f"label-tree oracle gain of per-view family choice >= "
                                 f"{CFG.precheck_min_gain_pct} % on training views (rule 4)")


def train_models() -> Stage:
    """Per seed: the classifier, one recursive model per family, and arm A2's shared model."""
    def fn(ctx: Context):
        try:
            import torch  # noqa: F401
        except ImportError:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        dataset = Path(ctx.out["dataset"])
        records = _records(ctx)
        train = _train_views(ctx)
        walk = _walker(ctx)

        batches: Dict[str, TR.NodeBatch] = {}
        widened: List[TR.NodeBatch] = []
        for family in CFG.families:
            rows, index = A.label_rows(Path(ctx.out["hiers"][family]), train, family, CFG.family_ids)
            walked = walk(rows, train, f"label_{family}")
            A.assert_walk_matches_labels(walked, index)
            batches[family] = TR.label_batch(walked, rows, family)
            widened.append(TR.label_batch(walked, rows, family, A.family_one_hot(family, CFG.families)))
        shared = TR.merge_batches(widened)

        selector_labels = {int(v): f for v, f in ctx.out["train_best_family"].items()}
        selectors: Dict[str, Dict] = {}
        models: Dict[str, Dict[str, str]] = {}
        for seed in ctx.p["seeds"]:
            seed_dir = ctx.stage_dir / f"seed{seed}"
            selectors[str(seed)] = FS.train_selector(records, selector_labels, CFG.families, seed=seed,
                                                     epochs=ctx.p["selector_epochs"], out_dir=seed_dir / "selector",
                                                     dataset=dataset)
            ctx.metrics[f"selector_train_accuracy_seed{seed}"] = round(selectors[str(seed)]["train_accuracy"], 4)
            models[str(seed)] = {}
            for family in CFG.families:
                info = TR.train_step_model(batches[family], seed=seed, epochs=ctx.p["epochs"],
                                           out_dir=seed_dir / family, dataset=dataset)
                print(f"seed {seed} {family}: loss {info['first_loss']:.4f} -> {info['final_loss']:.4f} "
                      f"on {info['internal_nodes']} splits")
                models[str(seed)][family] = info["onnx"]
            info = TR.train_step_model(shared, seed=seed, epochs=ctx.p["epochs"], out_dir=seed_dir / A.ARM_A2,
                                       dataset=dataset, extra_camera=len(CFG.families))
            print(f"seed {seed} {A.ARM_A2}: loss {info['first_loss']:.4f} -> {info['final_loss']:.4f} "
                  f"on {info['internal_nodes']} splits")
            models[str(seed)][A.ARM_A2] = info["onnx"]
        return {"selectors": selectors, "step_models": models}
    return Stage("train", fn, "per seed: view classifier, one recursive model per family, arm A2's shared model")


def predict() -> Stage:
    """Run the deployed graphs on the held-out views: one rollout per arm and seed."""
    def fn(ctx: Context):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                             "cannot be run (rule 9: no stand-in predictions)")
        records = _records(ctx)
        heldout = _heldout_views(ctx)
        walk = _walker(ctx)
        dataset_sha = po.sha256_file(Path(ctx.out["dataset"]))
        levels = ctx.p["levels"]
        rollouts: Dict[str, Dict[str, Dict]] = {}
        for seed in ctx.p["seeds"]:
            selector = ctx.out["selectors"][str(seed)]
            model = ctx.out["step_models"][str(seed)]
            for path in [selector["onnx"], *model.values()]:
                if po.train_dataset_sha(Path(path)) != dataset_sha:
                    raise fc.StepFailed(f"{path} was not trained on {ctx.out['dataset']}")
            chosen = FS.select_families(FS.encode_poses(records[heldout], Path(selector["stats"])), Path(selector["onnx"]))
            family_of_view = {v: CFG.families[i] for v, i in zip(heldout, chosen)}
            correct = sum(family_of_view[v] == ctx.out["heldout_best_family"][str(v)] for v in heldout)
            ctx.metrics[f"selector_heldout_accuracy_seed{seed}"] = round(correct / len(heldout), 4)
            for f in CFG.families:
                ctx.metrics[f"selected_views_{f}_seed{seed}"] = float(sum(x == f for x in family_of_view.values()))

            per_family = {f: TR.StepChoice(f, TR.StepSession(Path(model[f]))) for f in CFG.families}
            shared = TR.StepSession(Path(model[A.ARM_A2]))
            arms = {
                A.ARM_A0: (lambda _v: per_family["axis"], [model["axis"]]),
                A.ARM_A1: (lambda v: per_family[family_of_view[v]],
                           [selector["onnx"], *[model[f] for f in CFG.families]]),
                A.ARM_A2: (lambda v: TR.StepChoice(family_of_view[v], shared,
                                                   A.family_one_hot(family_of_view[v], CFG.families)),
                           [selector["onnx"], model[A.ARM_A2]]),
            }
            for arm, (choice, graphs) in arms.items():
                tag = f"{arm}_seed{seed}"
                trees = TR.predict_trees(heldout, choice, levels, walk, CFG.family_ids, tag)
                rows = TR.trees_to_rows(trees)
                allowed = {v: "axis" for v in heldout} if arm == A.ARM_A0 else family_of_view
                A.assert_rows_in_family(rows, allowed, CFG.family_ids)
                rollouts.setdefault(arm, {})[str(seed)] = {"rows": rows, "graphs": graphs}
        path = ctx.stage_dir / "rollouts.json"
        path.write_text(json.dumps(rollouts), encoding="utf-8")
        return {"rollouts": str(path)}
    return Stage("predict", fn, "autoregressive rollout of every arm's deployed graphs on the held-out views")


def _rollouts(ctx: Context) -> Dict:
    return json.loads(Path(ctx.out["rollouts"]).read_text(encoding="utf-8"))


def score() -> Stage:
    """Fairness (plan Stage 3 Item 4): every arm, same tool, same views and rays, same Ct and Ci
    (the dataset's). The axis label file only supplies the tool's reference cost."""
    def fn(ctx: Context):
        results: Dict[str, Dict[str, Dict]] = {}
        provenance = []
        for arm, by_seed in _rollouts(ctx).items():
            for seed, roll in by_seed.items():
                name = f"{arm}_seed{seed}"
                data, costs, prov = _score(ctx, name, roll["rows"], ctx.out["hiers"]["axis"],
                                           _set_sha(roll["graphs"]), ";".join(roll["graphs"]))
                provenance.append(prov.__dict__)
                results.setdefault(arm, {})[seed] = {"costs": {str(v): c for v, c in costs.items()},
                                                     "degenerate": int(data["degenerateCount"]),
                                                     "costRatio": float(data["costRatio"]),
                                                     "oracleCostRatio": float(data["oracleCostRatio"])}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(results), encoding="utf-8")
        return {"scores": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "nosp_pred_eval tree mode on every arm and seed: trees built and traced whole")


def parity() -> Stage:
    """Plan Stage 3 Item 4: the built trees against an all-triangles loop on a ray sample. A
    mismatch means the tree loses triangles, so nothing measured on it counts: ERROR."""
    def fn(ctx: Context):
        exe = S.require_binary(A.TREE_TOOL, "recursive-node-wise-with-view-selection")
        rays = hits = mismatches = 0
        for arm, by_seed in _rollouts(ctx).items():
            for seed, roll in by_seed.items():
                csv_path = ctx.stage_dir / f"{arm}_seed{seed}.csv"
                po.write_predictions_csv(csv_path, "tree", roll["rows"], onnx=Path("none"), model_sha256="parity",
                                         train_sha256="parity", eval_sha256="parity")
                proc = fc.run([exe, "parity", "--dataset", ctx.out["dataset"], "--rows", csv_path,
                               "--max-views", str(ctx.p["parity_views"]), "--samples", str(ctx.p["parity_samples"])],
                              log=ctx.stage_dir / f"{arm}_seed{seed}.log")
                fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
                rays += int(fields["rays"])
                hits += int(fields["hits"])
                mismatches += int(fields["mismatches"])
        if not hits:
            raise fc.StepFailed("the parity sample hit no triangle, so it checked nothing")
        ctx.metrics["parity_rays"] = float(rays)
        ctx.metrics["parity_hits"] = float(hits)
        ctx.metrics["parity_mismatches"] = float(mismatches)  # any mismatch has already ended the flow
        return {}
    return Stage("parity", fn, "every arm's built trees vs an all-triangles loop on a ray sample")


def summary() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        label_costs = json.loads(Path(ctx.out["label_costs"]).read_text(encoding="utf-8"))
        heldout = {str(v) for v in _heldout_views(ctx)}

        def costs(arm: str, seed: str) -> Dict[int, float]:
            got = scores[arm][seed]["costs"]
            if set(got) != heldout:
                raise fc.StepFailed(f"{arm} seed {seed} was not scored on exactly the held-out views")
            return {int(v): float(c) for v, c in got.items()}

        oracle = {int(v): min(label_costs[f][v] for f in CFG.families) for v in heldout}
        rows, table = [], []
        for seed in (str(s) for s in ctx.p["seeds"]):
            a0, a1, a2 = costs(A.ARM_A0, seed), costs(A.ARM_A1, seed), costs(A.ARM_A2, seed)
            ratio = A.pooled_ratio(a1, a0)
            rows.append({"unit": f"seed {seed}", "ratio_vs_axis_recursive": ratio})
            a2_ratio = A.pooled_ratio(a2, a0)
            ablation = A.pooled_ratio(a1, a2)
            oracle_ratio = A.pooled_ratio(oracle, a0)
            ctx.metrics[f"ratio_vs_axis_recursive_seed{seed}"] = round(ratio, 5)
            ctx.metrics[f"a2_vs_a0_seed{seed}"] = round(a2_ratio, 5)
            ctx.metrics[f"a1_vs_a2_seed{seed}"] = round(ablation, 5)
            ctx.metrics[f"label_oracle_vs_a0_seed{seed}"] = round(oracle_ratio, 5)
            degenerate = [scores[arm][seed]["degenerate"] for arm in (A.ARM_A0, A.ARM_A1, A.ARM_A2)]
            table.append(f"| {seed} | {ratio:.5f} | {a2_ratio:.5f} | {ablation:.5f} | {oracle_ratio:.5f} | "
                         f"{ctx.metrics[f'selector_heldout_accuracy_seed{seed}']:.4f} | "
                         f"{degenerate[0]} / {degenerate[1]} / {degenerate[2]} |")
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["seeds"]))
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"held-out views: {len(heldout)}, tree levels: {ctx.p['levels']}  ", f"gate: {GATE}  ",
                 f"{PROVISIONAL}.", "", f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 "| seed | A1 / A0 (GATE) | A2 / A0 | A1 / A2 (ablation) | best label tree per view / A0 | "
                 "classifier held-out accuracy | degenerate views A0 / A1 / A2 |",
                 "|---:|---:|---:|---:|---:|---:|---:|", *table, "",
                 "Only A1 / A0 decides. The rest is reported. A view is degenerate when at least one of its "
                 "predicted splits was refused, or it had none: SAH from that node down.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=PROVISIONAL)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter so that editing it re-runs the flow. Three levels:
        # the labels' depth, and all a tree-mode row can hold (nodes 0..6).
        common=dict(shells=None, datagen_seed=1337, max_depth=3, levels=3, seeds=[1337, 7, 42],
                    config=json.loads(A.CONFIG.read_text(encoding="utf-8"))),
        # Views, rays, epochs and held-out views are the control's (idea 09). The classifier's
        # epochs follow the family-root models of idea 06.
        full=dict(views=240, rays=64, epochs=60, views_holdout=60, selector_epochs=200, precheck_stops=True,
                  parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=2, views_holdout=6, selector_epochs=2,
                   precheck_stops=False, parity_views=2, parity_samples=64),
    ),
    stages=[S.datagen(), labels(), precheck(), train_models(), predict(), score(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
