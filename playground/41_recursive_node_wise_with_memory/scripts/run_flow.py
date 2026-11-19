"""
Idea 41 - recursive node-wise with memory, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_recursive_node_wise_with_memory.md

Idea 09's recursive predictor at depth 3, given explicit inputs about its parent's split. Four
arms, each adding one input, all trained the same way, rolled out autoregressively and scored by
nosp_pred_eval tree mode on the same held-out views and rays:

    M0   hidden state only (the control, trained here)
    M1   + the parent's prediction
    M2   + a geometric residual of the parent's split (the gate's arm)
    M3   + a measured residual: rays traced per node, so an upper bound and never deployable

Every number is measured (rule 9). Labels and the measured residual: x41_memory_tree, the labeler
on the node a tree actually reached. Trees: nodes 0..6, what nosp_pred_eval and x38_family_tree
hold. The pre-check runs M0 and M3 first, so a flow that cannot pass stops before M1 and M2.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import json
import pickle
import sys
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common as fc  # type: ignore # noqa: E402
import memory_tool as T  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_memory as TR  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG = T.load_config()

GATE = "for every seed: pooled M2 (parent prediction + geometric residual) cost / pooled M0 (hidden state only) cost at depth 3 on the held-out views <= 0.99"

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_hidden_only", "<=", CFG.gate_max_ratio),),
    quantifier_phrase="for every seed:",
    min_units=3, model_scored=True, min_seeds_full=3,
    baseline="idea 09's architecture, retrained at depth 3",
    notes="pooled nosp_pred_eval pred_cost over the held-out views, arm M2 / arm M0; "
          "thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
BOUND_ARMS = (T.CONTROL_ARM, T.UPPER_BOUND_ARM)
OTHER_ARMS = tuple(a.name for a in CFG.arms if a.name not in BOUND_ARMS)


# -- helpers --------------------------------------------------------------------------

def _tool() -> Path:
    return S.require_binary(T.TREE_TOOL, "recursive-node-wise-with-memory")


def _walker(ctx: Context) -> T.Walk:
    return T.tree_walker(_tool(), Path(ctx.out["dataset"]), ctx.stage_dir / "walks")


def _split(ctx: Context) -> Tuple[List[int], List[int]]:
    return T.split_views(ctx.out["view_count"], ctx.p["views_holdout"], CFG.split_seed)


def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], model_sha: str, onnx: str):
    """Fingerprinted tree CSV -> nosp_pred_eval. Returns ({view: pred_cost}, degenerate views,
    provenance). The tool's own eta gate decides nothing here, so no --required-eta is passed."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(ctx.out["dataset"]))
    pred = ctx.stage_dir / f"{name}.csv"
    prov = po.write_predictions_csv(pred, "tree", rows, onnx=Path(onnx), model_sha256=model_sha, train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ctx.out["dataset"], "--hier", ctx.out["hier"], "--predictions", pred, "--out", prefix,
                   "--split-name", name], log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = list(csv.DictReader(f))
    return ({int(r["view_id"]): float(r["pred_cost"]) for r in views}, sum(int(r["degenerate"]) > 0 for r in views), prov)


def _train_arms(ctx: Context, names: Sequence[str]) -> Dict[str, Dict[str, str]]:
    """Per seed: each named arm, from the same label trees on the same training views."""
    if TR.torch is None:
        raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        raise Incomplete("onnxruntime is not installed in the flow interpreter; training rolls out the exported "
                         "graph, and no stand-in predictions are allowed (rule 9)")
    dataset = Path(ctx.out["dataset"])
    train, _ = _split(ctx)
    with open(ctx.out["label_trees"], "rb") as f:
        all_trees = pickle.load(f)
    base = {v: all_trees[v] for v in train}
    walk = _walker(ctx)
    models: Dict[str, Dict[str, str]] = {}
    for seed in ctx.p["seeds"]:
        for name in names:
            info = TR.train_arm(CFG.arm(name), base, seed=seed, epochs=ctx.p["epochs"], rates=CFG.predicted_parent_rates,
                                levels=CFG.levels, walk=walk, out_dir=ctx.stage_dir / f"seed{seed}" / name, dataset=dataset,
                                tag=f"{name}_seed{seed}")
            print(f"seed {seed} {name}: loss {info['first_loss']:.4f} -> {info['final_loss']:.4f} on {info['rows']} rows")
            models.setdefault(str(seed), {})[name] = info["onnx"]
    return models


def _score_arms(ctx: Context, names: Sequence[str], models: Dict[str, Dict[str, str]]) -> Dict:
    """Roll out each arm's deployed graph on the held-out views and score it. Fairness (plan Stage
    3 Item 4): every arm, same tool, same views and rays, same Ct and Ci (the dataset's). The
    label file only supplies the tool's reference cost."""
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                         "cannot be run (rule 9: no stand-in predictions)")
    _, heldout = _split(ctx)
    walk = _walker(ctx)
    dataset_sha = po.sha256_file(Path(ctx.out["dataset"]))
    results: Dict[str, Dict[str, Dict]] = {}
    provenance = []
    for seed in ctx.p["seeds"]:
        for name in names:
            graph = models[str(seed)][name]
            if po.train_dataset_sha(Path(graph)) != dataset_sha:
                raise fc.StepFailed(f"{graph} was not trained on {ctx.out['dataset']}")
            tag = f"{name}_seed{seed}"
            trees = TR.rollout(heldout, TR.StepSession(Path(graph)), CFG.arm(name), CFG.levels, walk, tag)
            rows = TR.tree_rows(trees)
            costs, degenerate, prov = _score(ctx, tag, rows, po.sha256_file(Path(graph)), graph)
            provenance.append(prov.__dict__)
            results.setdefault(name, {})[str(seed)] = {"rows": rows, "graph": graph, "costs": {str(v): c for v, c in costs.items()},
                                                       "degenerate": degenerate}
    path = ctx.stage_dir / "scores.json"
    path.write_text(json.dumps(results), encoding="utf-8")
    return {"path": str(path), "provenance": provenance}


def _scores(ctx: Context) -> Dict[str, Dict[str, Dict]]:
    out: Dict[str, Dict[str, Dict]] = {}
    for key in ("scores_bound", "scores_other"):
        out.update(json.loads(Path(ctx.out[key]).read_text(encoding="utf-8")))
    return out


def _costs(ctx: Context, scored: Dict, arm: str, seed: str) -> Dict[int, float]:
    heldout = {str(v) for v in _split(ctx)[1]}
    got = scored[arm][seed]["costs"]
    if set(got) != heldout:
        raise fc.StepFailed(f"{arm} seed {seed} was not scored on exactly the held-out views")
    return {int(v): float(c) for v, c in got.items()}


# -- stages -----------------------------------------------------------------------------

def labels() -> Stage:
    """The label trees, one level at a time through the same tool and rollout training uses, tied
    plane for plane to the engine labeler, whose file also gives nosp_pred_eval its --hier."""
    def fn(ctx: Context):
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        count = int(prov["record_count"])  # the tool refuses a dataset whose records and poses disagree
        hier = ctx.stage_dir / "axis.hier"
        fc.run([S.require_binary(T.AXIS_LABELS, "multi-level-mixed-family-labels"), "--mesh", prov["mesh_path"], "--out", hier,
                "--views", str(count), "--rays", str(prov["ray_grid"]), "--seed", str(ctx.p["datagen_seed"]),
                "--max-depth", str(CFG.levels), "--families", "axis", "--dataset", ds], log=ctx.stage_dir / "axis.log")
        # The fullest arm's rollout: M3 needs each label split measured too, and nothing else differs.
        trees = TR.rollout(range(count), None, CFG.arm(T.UPPER_BOUND_ARM), CFG.levels, _walker(ctx), "label", rate=0.0, with_targets=True)
        rows = TR.tree_rows(trees, fill_empty=False)
        ctx.metrics["labels_checked_against_hier"] = float(T.assert_rows_match_hier(rows, T.hier_rows(hier, range(count))))
        treeless = sorted(set(range(count)) - {int(r[0]) for r in rows})
        if treeless:
            raise fc.StepFailed(f"views {treeless[:8]} have no label split, so nothing can be learned there")
        path = ctx.stage_dir / "label_trees.pkl"
        with open(path, "wb") as f:
            pickle.dump(trees, f)
        return {"label_trees": str(path), "hier": str(hier), "view_count": count}
    return Stage("labels", fn, "label trees through x41_memory_tree, checked plane for plane against nosp_hier_datagen")


def train_bound() -> Stage:
    def fn(ctx: Context):
        return {"models_bound": _train_arms(ctx, BOUND_ARMS)}
    return Stage("train_bound", fn, "per seed: the control M0 and the upper bound M3, under scheduled sampling")


def score_bound() -> Stage:
    def fn(ctx: Context):
        scored = _score_arms(ctx, BOUND_ARMS, ctx.out["models_bound"])
        return {"scores_bound": scored["path"], "prediction_provenance": scored["provenance"]}
    return Stage("score_bound", fn, "autoregressive rollout of M0 and M3 on the held-out views; nosp_pred_eval tree mode")


def precheck() -> Stage:
    """Plan 5.1: if M3 does not reach the threshold, no deployable arm is expected to, so the flow
    ends FAIL. It reads the gate's own quantifier: M3 must reach it on every seed. A quick run
    reports the ratio and continues, since it has to prove the wiring of the stages after this one."""
    def fn(ctx: Context):
        scored = json.loads(Path(ctx.out["scores_bound"]).read_text(encoding="utf-8"))
        ratios = {}
        for seed in (str(s) for s in ctx.p["seeds"]):
            ratios[seed] = T.pooled_ratio(_costs(ctx, scored, T.UPPER_BOUND_ARM, seed), _costs(ctx, scored, T.CONTROL_ARM, seed))
            ctx.metrics[f"upper_bound_ratio_seed{seed}"] = round(ratios[seed], 5)
        lines = [f"# {ctx.idea.name} - pre-check ({ctx.mode} run)", "", f"dataset: `{ctx.out['dataset']}`  ", "",
                 "| seed | pooled M3 / pooled M0, held-out views |", "|---:|---:|",
                 *[f"| {seed} | {ratio:.5f} |" for seed, ratio in ratios.items()], "",
                 f"**M3 must reach {CFG.precheck_max_ratio} on every seed.**", ""]
        (ctx.stage_dir / "precheck.md").write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        missed = {s: r for s, r in ratios.items() if r > CFG.precheck_max_ratio}
        if missed and ctx.p["precheck_stops"]:
            text = ", ".join(f"seed {s} {r:.5f}" for s, r in missed.items())
            raise GateFailed(f"the measured-residual upper bound does not reach {CFG.precheck_max_ratio}: {text}; {PROVISIONAL}",
                             {f"upper_bound_ratio_seed{s}": round(r, 5) for s, r in ratios.items()})
        return {}
    return Stage("precheck", fn, f"M3 / M0 <= {CFG.precheck_max_ratio} on every seed (plan 5.1, rule 4)")


def train_other() -> Stage:
    def fn(ctx: Context):
        return {"models_other": _train_arms(ctx, OTHER_ARMS)}
    return Stage("train_other", fn, "per seed: M1 and M2, under the same scheduled sampling")


def score_other() -> Stage:
    def fn(ctx: Context):
        scored = _score_arms(ctx, OTHER_ARMS, ctx.out["models_other"])
        return {"scores_other": scored["path"],
                "prediction_provenance": [*ctx.out["prediction_provenance"], *scored["provenance"]]}
    return Stage("score_other", fn, "autoregressive rollout of M1 and M2 on the held-out views; nosp_pred_eval tree mode")


def parity() -> Stage:
    """Plan Stage 3 Item 4: the built trees against an all-triangles loop on a ray sample, by idea
    38's tool. A mismatch means the tree loses triangles, so nothing measured on it counts: ERROR."""
    def fn(ctx: Context):
        exe = S.require_binary(T.PARITY_TOOL, "recursive-node-wise-with-view-selection")
        rays = hits = mismatches = 0
        for arm, by_seed in _scores(ctx).items():
            for seed, scored in by_seed.items():
                csv_path = ctx.stage_dir / f"{arm}_seed{seed}.csv"
                T.write_rows(csv_path, scored["rows"])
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
        scored = _scores(ctx)
        _, heldout = _split(ctx)
        with open(ctx.out["label_trees"], "rb") as f:
            all_trees = pickle.load(f)
        label_costs, _, _ = _score(ctx, "label_tree", TR.tree_rows({v: all_trees[v] for v in heldout}), "label", "none")
        rows, table = [], []
        for seed in (str(s) for s in ctx.p["seeds"]):
            control = _costs(ctx, scored, T.CONTROL_ARM, seed)
            ratios = {a.name: T.pooled_ratio(_costs(ctx, scored, a.name, seed), control) for a in CFG.arms}
            label_ratio = T.pooled_ratio(label_costs, control)
            rows.append({"unit": f"seed {seed}", "ratio_vs_hidden_only": ratios[T.GATE_ARM]})
            ctx.metrics[f"ratio_vs_hidden_only_seed{seed}"] = round(ratios[T.GATE_ARM], 5)
            ctx.metrics[f"m1_vs_m0_seed{seed}"] = round(ratios["M1"], 5)
            ctx.metrics[f"m3_vs_m0_seed{seed}"] = round(ratios[T.UPPER_BOUND_ARM], 5)
            ctx.metrics[f"label_tree_vs_m0_seed{seed}"] = round(label_ratio, 5)
            degenerate = " / ".join(str(scored[a.name][seed]["degenerate"]) for a in CFG.arms)
            table.append(f"| {seed} | {ratios[T.GATE_ARM]:.5f} | {ratios['M1']:.5f} | {ratios[T.UPPER_BOUND_ARM]:.5f} | "
                         f"{label_ratio:.5f} | {degenerate} |")
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["seeds"]))
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"held-out views: {len(heldout)}, tree levels: {CFG.levels}  ", f"gate: {GATE}  ",
                 f"{PROVISIONAL}.", "", f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 "| seed | M2 / M0 (GATE) | M1 / M0 | M3 / M0 (upper bound) | label tree / M0 | degenerate views M0 / M1 / M2 / M3 |",
                 "|---:|---:|---:|---:|---:|---:|", *table, "",
                 "Only M2 / M0 decides. The rest is reported. A view is degenerate when at least one of its "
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
        # The config is a parameter so that editing it re-runs the flow.
        common=dict(shells=None, datagen_seed=1337, seeds=[1337, 7, 42], config=json.loads(T.CONFIG.read_text(encoding="utf-8"))),
        # Views, rays, epochs and held-out views are the control's (idea 09).
        full=dict(views=240, rays=64, epochs=60, views_holdout=60, precheck_stops=True, parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=4, views_holdout=6, precheck_stops=False,
                   parity_views=2, parity_samples=64),
    ),
    stages=[S.datagen(), labels(), train_bound(), score_bound(), precheck(), train_other(), score_other(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
