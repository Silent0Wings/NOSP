"""
Idea 61 - CONFIRMATION of idea 47 (passing-ideas review 2026-11-07, owner round 7; gate in
.ignore/owner_decisions.md "Round 7 confirmation-idea gates" item 3, declared before any code or run).
Changes vs idea 47, nothing else: 1024 views with 256 held out (was 240 / 60), and H0 trains 120
epochs (idea 09's recipe, as idea 47 declares; 47 trained 60). Same gate, arms and tools.
Plan: .ignore/implementation/plan_passing_ideas_confirmations.md. Idea 47 is untouched.

Idea 47 - hybrid global local split, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_hybrid_global_local_split.md

One fixed root plane for all views, chosen on the training views, with idea 09's node-wise prediction
below it. Every arm is scored by nosp_pred_eval tree mode on the same held-out views and rays, at the
same depth, with SAH below the predicted levels:

    H0          idea 09's recipe, fully node-wise (the control)
    H1          the fixed root, then a model trained on labels below that root (the gate's arm)
    H2          each view's own label root, then H0's model (reported)
    heuristic   the longest axis at t = 0.5 at every node (the gate's second baseline)

Every number is measured (rule 9). nosp_pred_eval also traces the SAH tree of every view, so each
arm's cost against SAH is in the report and the verdict: the gate compares against H0 and the
heuristic only, and passing it does not mean beating SAH.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Dict, Mapping, Optional, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_hybrid as H  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG = H.load_config()

GATE = ("for every seed: pooled H1 (fixed root + node-wise below) cost / pooled H0 (fully node-wise) cost on the held-out views "
        "<= 1.0, and pooled H1 cost / pooled depth-2 heuristic cost < 1.0")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_node_wise", "<=", CFG.max_ratio_vs_node_wise),
              Criterion("ratio_vs_heuristic", "<", CFG.below_ratio_vs_heuristic)),
    quantifier_phrase="for every seed:",
    min_units=3, baseline="idea 09's recipe and the longest-axis heuristic", baseline_nested=False,
    model_scored=True, min_seeds_full=3,
    notes="pooled nosp_pred_eval pred_cost over the held-out views, depth 2, SAH below; H1 / H0 and H1 / heuristic; "
          "H1's model is its own, so neither baseline is one of its choices; "
          "thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "gate declared under owner round 7 (owner_decisions.md, round 7 confirmation-idea gates, item 3)"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 5: the repository's frozen cost weights
OWNER = "hybrid-global-local-split"


# -- helpers --------------------------------------------------------------------------

def _walk_exe() -> Path:
    return S.require_binary(H.TREE_TOOL, "recursive-node-wise-with-view-selection")


def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], hier: str, graph: Optional[str]):
    """Fingerprinted tree CSV -> nosp_pred_eval. Returns ({view: its measured row}, provenance). The
    tool's own eta gate decides nothing here, so no --required-eta is passed. `graph` is None for an
    arm with no model, whose rows then carry no model fingerprint and no provenance."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(ctx.out["dataset"]))
    pred = ctx.stage_dir / f"{name}.csv"
    prov = po.write_predictions_csv(pred, "tree", rows, onnx=Path(graph) if graph else Path("none"),
                                    model_sha256=po.sha256_file(Path(graph)) if graph else "no-model",
                                    train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ctx.out["dataset"], "--hier", hier, "--predictions", pred, "--out", prefix,
                   "--split-name", name], log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = {int(r["view_id"]): {"cost": float(r["pred_cost"]), "sah": float(r["sah_cost_rebuilt"]),
                                     "label": float(r["opt_cost"]), "degenerate": int(r["degenerate"])}
                 for r in csv.DictReader(f)}
    return views, (prov.__dict__ if graph else None)


def _same_views(got: Mapping[int, object], views: Sequence[int], name: str) -> None:
    if set(got) != {int(v) for v in views}:
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ {int(v) for v in views})[:8]}")


def _train_recipe(ctx: Context, hier: str, mesh: str, tag: str) -> Tuple[Dict[str, str], Tuple[list, list]]:
    """Idea 09's recipe, unchanged, by its own script, per seed. The dataset's fingerprint is stamped
    afterwards, because this flow refuses to score a model not tied to its dataset."""
    try:
        import onnx  # noqa: F401
        import onnxruntime  # noqa: F401
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    models: Dict[str, str] = {}
    split = None
    hier_sha = po.sha256_file(Path(hier))
    for seed in ctx.p["seeds"]:
        out_dir = ctx.stage_dir / f"seed{seed}"
        fc.run([fc.PY, fc.TRAINING / "train_recursive_predictor.py", "--hier", hier, "--mesh", mesh, "--out-dir", out_dir,
                "--seed", str(seed), "--epochs", str(ctx.p["epochs"]), "--views-holdout", str(ctx.p["views_holdout"]),
                "--device", "cpu"], log=ctx.stage_dir / f"train_seed{seed}.log")
        run = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
        if run["hier_sha256"] != hier_sha:
            raise fc.StepFailed(f"seed {seed} did not train on {hier}")
        if int(run["split_seed"]) != CFG.split_seed:
            raise fc.StepFailed(f"the trainer's split seed is {run['split_seed']}; configs/hybrid.json records {CFG.split_seed}")
        this_split = (run["train_view_indices"], run["holdout_view_indices"])
        if split is not None and this_split != split:
            raise fc.StepFailed(f"seed {seed} split the views differently from the seed before it")
        split = this_split
        metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
        ctx.metrics[f"{tag}_holdout_axis_accuracy_seed{seed}"] = round(float(metrics["best_holdout_axis_accuracy"]), 5)
        graph = out_dir / "model.onnx"
        stamp_onnx(graph, provenance_for_dataset(ctx.out["dataset"]))
        models[str(seed)] = str(graph)
    return models, split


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
    def fn(ctx: Context):
        models, split = _train_recipe(ctx, ctx.out["hier"], ctx.out["mesh"], "h0")
        return {"h0_models": models, "train_views": split[0], "heldout": split[1]}
    return Stage("train_control", fn, "train_recursive_predictor.py per seed: H0, idea 09's recipe on the training views")


def choose_root() -> Stage:
    """Plan Stage 2 Item 1: the lowest pooled measured cost among the root candidates, training views
    only. One root for all seeds: the labels and the split do not depend on the seed."""
    def fn(ctx: Context):
        costs = H.root_cost_vectors(Path(ctx.out["hier"]), ctx.out["train_views"])  # the held-out views are not read
        root, pooled = H.select_fixed_root(costs, ctx.out["train_views"], CFG.sweep_steps)
        ctx.metrics["fixed_root_axis"] = float(root.axis)
        ctx.metrics["fixed_root_t"] = round(root.t, 5)
        ctx.metrics["fixed_root_regret_train"] = round(H.root_regret(costs, root, ctx.out["train_views"]), 5)
        print(f"fixed root: axis {root.axis}, t {root.t:.4f}, candidate {root.candidate}, pooled training cost {pooled:.1f}")
        return {"root": {"candidate": root.candidate, "axis": root.axis, "t": root.t}}
    return Stage("choose_root", fn, "lowest pooled sweep cost over the training views: one root plane for all views")


def _root(ctx: Context) -> H.FixedRoot:
    return H.FixedRoot(**ctx.out["root"])


def label_below_root() -> Stage:
    """Plan Stage 2 Item 2: labels below that root. The written file is read back and its root checked."""
    def fn(ctx: Context):
        root = _root(ctx)
        hier = ctx.stage_dir / "below_root.hier"
        fc.run([S.require_binary(H.ROOT_TOOL, OWNER), "--dataset", ctx.out["dataset"], "--axis", str(root.axis),
                "--t", repr(root.t), "--out", hier, "--max-depth", str(CFG.label_depth)],
               log=ctx.stage_dir / "label_below_root.log")
        H.check_label_roots(hier, root)
        return {"below_hier": str(hier)}
    return Stage("label_below_root", fn, "hgl_label_below_root: greedy trees below the fixed root, on the dataset's poses")


def train_below_root() -> Stage:
    def fn(ctx: Context):
        models, split = _train_recipe(ctx, ctx.out["below_hier"], ctx.out["mesh"], "h1")
        if list(split) != [ctx.out["train_views"], ctx.out["heldout"]]:
            raise fc.StepFailed("the below-root model split the views differently from the control")
        return {"h1_models": models}
    return Stage("train_below_root", fn, "train_recursive_predictor.py per seed: H1, the same recipe on the labels below the root")


def rollouts() -> Stage:
    """Every arm's depth-2 trees on the held-out views: the deployed graphs, autoregressively."""
    def fn(ctx: Context):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                             "cannot be run (rule 9: no stand-in predictions)")
        heldout = ctx.out["heldout"]
        walk = H.tree_walker(_walk_exe(), Path(ctx.out["dataset"]), ctx.stage_dir / "walks")
        dataset_sha = po.sha256_file(Path(ctx.out["dataset"]))
        root = _root(ctx)
        fixed = {int(v): H.Split(0, root.axis, root.t) for v in heldout}
        own = H.label_root_splits(Path(ctx.out["hier"]), heldout)
        trees: Dict[str, Dict] = {"heuristic": {"rows": H.rows_of(H.rollout(heldout, H.heuristic_chooser, CFG.levels, walk, "heuristic"))}}
        for seed in (str(s) for s in ctx.p["seeds"]):
            h0_graph, h1_graph = ctx.out["h0_models"][seed], ctx.out["h1_models"][seed]
            for graph in (h0_graph, h1_graph):
                if po.train_dataset_sha(Path(graph)) != dataset_sha:
                    raise fc.StepFailed(f"{graph} is not bound to {ctx.out['dataset']}")
            h0, h1 = H.model_chooser(H.StepSession(Path(h0_graph))), H.model_chooser(H.StepSession(Path(h1_graph)))
            trees[seed] = {
                "H0": H.rows_of(H.rollout(heldout, h0, CFG.levels, walk, f"seed{seed}_H0")),
                "H1": H.rows_of(H.rollout(heldout, h1, CFG.levels, walk, f"seed{seed}_H1", roots=fixed)),
                "H2": H.rows_of(H.rollout(heldout, h0, CFG.levels, walk, f"seed{seed}_H2", roots=own)),
            }
        path = ctx.stage_dir / "trees.json"
        path.write_text(json.dumps(trees), encoding="utf-8")
        return {"trees": str(path)}
    return Stage("rollouts", fn, "H0, H1, H2 and the heuristic: depth-2 trees of every held-out view")


def score_arms() -> Stage:
    """Plan Stage 2 Item 3 and Stage 3 Item 5: one tool, the same views and rays, Ct and Ci from the
    dataset. H1 is scored against its own label file, so the tool also proves that file reproduces
    (it refuses a label tree its resolver cannot rebuild), and pred_cost does not read that file."""
    def fn(ctx: Context):
        trees = json.loads(Path(ctx.out["trees"]).read_text(encoding="utf-8"))
        heldout = ctx.out["heldout"]
        scored: Dict[str, Dict] = {}
        heuristic, _ = _score(ctx, "heuristic", trees["heuristic"]["rows"], ctx.out["hier"], None)
        _same_views(heuristic, heldout, "heuristic")
        scored["heuristic"] = {str(v): row for v, row in heuristic.items()}
        provenance = []
        for seed in (str(s) for s in ctx.p["seeds"]):
            arms = {"H0": (ctx.out["h0_models"][seed], ctx.out["hier"]),
                    "H1": (ctx.out["h1_models"][seed], ctx.out["below_hier"]),
                    "H2": (ctx.out["h0_models"][seed], ctx.out["hier"])}
            scored[seed] = {}
            for arm, (graph, hier) in arms.items():
                views, prov = _score(ctx, f"seed{seed}_{arm}", trees[seed][arm], hier, graph)
                _same_views(views, heldout, f"seed {seed} {arm}")
                provenance.append(prov)
                for view, row in views.items():
                    if row["sah"] != heuristic[view]["sah"]:
                        raise fc.StepFailed(f"seed {seed} {arm} view {view}: SAH {row['sah']} but {heuristic[view]['sah']} "
                                            "for the heuristic: the arms did not trace the same rays")
                scored[seed][arm] = {str(v): row for v, row in views.items()}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(scored), encoding="utf-8")
        return {"arms": str(path), "prediction_provenance": provenance}
    return Stage("score_arms", fn, "every arm: nosp_pred_eval tree mode on the same views and rays, trees built and traced whole")


def parity() -> Stage:
    """Plan Stage 3 Items 1 and 5: every arm's built trees against an all-triangles loop on a ray
    sample, by idea 38's tool (BruteForceIndex has no ray API), each walked tree's leaves holding the
    root's triangles, and H1's root the fixed plane on every view. A mismatch: ERROR."""
    def fn(ctx: Context):
        exe = _walk_exe()
        walk = H.tree_walker(exe, Path(ctx.out["dataset"]), ctx.stage_dir / "walks")
        trees = json.loads(Path(ctx.out["trees"]).read_text(encoding="utf-8"))
        root = _root(ctx)
        heldout = ctx.out["heldout"]
        arms = {"heuristic": trees["heuristic"]["rows"]}
        for seed in (str(s) for s in ctx.p["seeds"]):
            arms.update({f"seed{seed}_{arm}": trees[seed][arm] for arm in ("H0", "H1", "H2")})
            at_root = [r for r in trees[seed]["H1"] if int(r[1]) == 0]
            if len(at_root) != len(heldout) or any((int(r[3]), float(r[4])) != (root.axis, root.t) for r in at_root):
                raise fc.StepFailed(f"seed {seed}: H1's root is not the fixed plane on every held-out view")
        rays = hits = mismatches = 0
        for name, rows in arms.items():
            csv_path = ctx.stage_dir / f"{name}.csv"
            H.write_rows(csv_path, rows)
            proc = fc.run([exe, "parity", "--dataset", ctx.out["dataset"], "--rows", csv_path, "--max-views", str(ctx.p["parity_views"]),
                           "--samples", str(ctx.p["parity_samples"])], log=ctx.stage_dir / f"{name}.log")
            fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
            rays += int(fields["rays"])
            hits += int(fields["hits"])
            mismatches += int(fields["mismatches"])
            for view, records in walk(rows, heldout, name).items():
                if not H.leaves_cover_root(records):
                    raise fc.StepFailed(f"{name} view {view}: the leaves do not hold the root's triangles")
        if not hits:
            raise fc.StepFailed("the parity sample hit no triangle, so it checked nothing")
        ctx.metrics["parity_rays"] = float(rays)
        ctx.metrics["parity_hits"] = float(hits)
        ctx.metrics["parity_mismatches"] = float(mismatches)  # any mismatch has already ended the flow
        return {}
    return Stage("parity", fn, "every arm's built trees vs an all-triangles loop on a ray sample; triangles conserved; H1's root fixed")


def summary() -> Stage:
    def fn(ctx: Context):
        scored = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        heldout = ctx.out["heldout"]

        def column(views: Mapping[str, Mapping[str, float]], key: str) -> Dict[int, float]:
            return {int(v): float(row[key]) for v, row in views.items()}

        heuristic = column(scored["heuristic"], "cost")
        sah = column(scored["heuristic"], "sah")
        regret = H.root_regret(H.root_cost_vectors(Path(ctx.out["hier"]), heldout), _root(ctx), heldout)
        ctx.metrics["fixed_root_regret_heldout"] = round(regret, 5)
        ctx.metrics["heuristic_vs_sah"] = round(H.pooled_ratio(heuristic, sah), 5)
        rows, table, sah_notes = [], [], []
        for seed in (str(s) for s in ctx.p["seeds"]):
            arms = scored[seed]
            h0, h1, h2 = (column(arms[a], "cost") for a in ("H0", "H1", "H2"))
            vs_node_wise, vs_heuristic = H.pooled_ratio(h1, h0), H.pooled_ratio(h1, heuristic)
            rows.append({"unit": f"seed {seed}", "ratio_vs_node_wise": vs_node_wise, "ratio_vs_heuristic": vs_heuristic})
            h1_sah, h0_sah, h2_sah = (H.pooled_ratio(c, sah) for c in (h1, h0, h2))
            labels_ratio = H.pooled_ratio(column(arms["H1"], "label"), column(arms["H0"], "label"))
            ctx.metrics[f"ratio_vs_node_wise_seed{seed}"] = round(vs_node_wise, 5)
            ctx.metrics[f"ratio_vs_heuristic_seed{seed}"] = round(vs_heuristic, 5)
            ctx.metrics[f"h1_vs_sah_seed{seed}"] = round(h1_sah, 5)
            ctx.metrics[f"h0_vs_sah_seed{seed}"] = round(h0_sah, 5)
            ctx.metrics[f"h2_vs_sah_seed{seed}"] = round(h2_sah, 5)
            ctx.metrics[f"h2_vs_h0_seed{seed}"] = round(H.pooled_ratio(h2, h0), 5)
            ctx.metrics[f"h1_labels_vs_h0_labels_seed{seed}"] = round(labels_ratio, 5)
            degenerate = " / ".join(str(sum(int(r["degenerate"]) > 0 for r in arms[a].values())) for a in ("H0", "H1", "H2"))
            table.append(f"| {seed} | {vs_node_wise:.5f} | {vs_heuristic:.5f} | {h1_sah:.5f} | {h0_sah:.5f} | {h2_sah:.5f} | "
                         f"{H.pooled_ratio(h2, h0):.5f} | {labels_ratio:.5f} | {degenerate} |")
            sah_notes.append(f"seed {seed} {h1_sah:.4f}")
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["seeds"]))
        root = _root(ctx)
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"held-out views: {len(heldout)}, predicted levels: {CFG.levels}  ",
                 f"fixed root: axis {root.axis}, t {root.t:.4f} (from {len(ctx.out['train_views'])} training views)  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 "| seed | H1 / H0 (GATE) | H1 / heuristic (GATE) | H1 / SAH | H0 / SAH | H2 / SAH | H2 / H0 | "
                 "H1 labels / H0 labels | degenerate views (H0 / H1 / H2) |",
                 "|---:|---:|---:|---:|---:|---:|---:|---:|---:|", *table, "",
                 f"Heuristic / SAH: {ctx.metrics['heuristic_vs_sah']:.5f}. Sweep cost of the fixed root / each view's cheapest root: "
                 f"{ctx.metrics['fixed_root_regret_train']:.5f} on the training views, {regret:.5f} on the held-out views.", "",
                 "Only H1 / H0 and H1 / heuristic decide. **The gate does not compare against SAH**, so a PASS with H1 / SAH above "
                 "1.0 means H1 kept up with the baselines and still cost more than a plain SAH tree. All costs here are "
                 "nosp_pred_eval's: the predicted levels, then SAH below them. Idea 09's own ratios come from nosp_recursive_eval, "
                 "which stops at the predicted levels, so they do not compare with these. H1's root is decided once on the training "
                 "views and always splits, while H0's model may stop at the root and leave that view to SAH; H2's root is each "
                 "view's own label root, an oracle choice no deployed model has. Label columns are the "
                 "depth-3 label trees of each file. A view is degenerate when a split was refused or it has none: SAH from that "
                 "node down.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        note = f"H1 / SAH (reported, not gated): {', '.join(sah_notes)}; {PROVISIONAL}"
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter so that editing it re-runs the flow.
        common=dict(shells=None, datagen_seed=1337, seeds=[1337, 7, 42], config=json.loads(H.CONFIG.read_text(encoding="utf-8"))),
        # Views, rays, epochs and held-out views are the control's (idea 09; 120 epochs since
        # 2026-11-05, tests/test_hybrid_flow.py checks it).
        full=dict(views=1024, rays=64, epochs=120, views_holdout=256, parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=4, views_holdout=6, parity_views=2, parity_samples=64),
    ),
    stages=[S.datagen(), labels(), train_control(), choose_root(), label_below_root(), train_below_root(), rollouts(),
            score_arms(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
