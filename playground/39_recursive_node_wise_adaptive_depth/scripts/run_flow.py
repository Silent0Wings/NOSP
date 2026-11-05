"""
Idea 39 - recursive node-wise adaptive depth, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_recursive_node_wise_adaptive_depth.md

Idea 09's recursive predictor plus a learned stop decision at each node, under a node budget.
Two arms per cap, rolled out autoregressively and scored by one tool on the same held-out views
and rays:

    fixed_capN      the fixed-depth recursive model (the control, trained here): every level
                    of the full tree of N nodes
    adaptive_capN   the budgeted model, best-first, never more than N nodes, down to 4 levels

Every number is measured (rule 9). Labels: greedy axis trees four levels deep, x39_adaptive_tree
label (nodes 0..6 are checked against nosp_hier_datagen). Stop labels and the pre-check: the
whole view traced once per rooted shape. Scores: x39_adaptive_tree score, which is
nosp_pred_eval's kernel on a deeper table, checked against nosp_pred_eval on every tree that
tool can hold (it stops at nodes 0..6, so it cannot score an adaptive tree of depth 4).

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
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

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import stop_labels as SL  # noqa: E402
import train_adaptive_depth as TR  # noqa: E402
import tree_tool as T  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG = T.load_config()

GATE = "for every seed: pooled adaptive-depth cost / pooled fixed-depth cost at equal total node count on the held-out views <= 0.98"

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_fixed_depth", "<=", CFG.gate_max_ratio),),
    quantifier_phrase="for every seed:",
    min_units=3, model_scored=True, min_seeds_full=3,
    baseline="fixed-depth recursive model at the same node cap",
    notes=f"pooled measured cost over the held-out views at a cap of {CFG.gate_node_cap} nodes, adaptive / fixed; "
          "thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
SCORER_REL_TOL = 1e-6


# -- helpers --------------------------------------------------------------------------

def _tool() -> Path:
    return S.require_binary(T.TREE_TOOL, "recursive-node-wise-adaptive-depth")


def _walker(ctx: Context) -> T.Walk:
    return T.tree_walker(_tool(), Path(ctx.out["dataset"]), ctx.stage_dir / "walks")


def _split(ctx: Context):
    return T.split_views(ctx.out["view_count"], ctx.p["views_holdout"], CFG.split_seed)


def _rows(ctx: Context) -> List[T.Row]:
    return T.read_tree_rows(Path(ctx.out["deep_labels"]))


def _pred_eval(ctx: Context, name: str, rows: Sequence[Sequence[float]]) -> Dict[int, Dict[str, float]]:
    """The cross-check: nosp_pred_eval on trees it can hold. Its tool gate decides nothing here,
    so no --required-eta is passed. The .hier only supplies its reference cost."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(ctx.out["dataset"]))
    pred = ctx.stage_dir / f"{name}_pred_eval.csv"
    po.write_predictions_csv(pred, "tree", rows, onnx=Path("none"), model_sha256="crosscheck", train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / f"{name}_pred_eval"
    proc = fc.run([exe, "--labels", ctx.out["dataset"], "--hier", ctx.out["hier"], "--predictions", pred, "--out", prefix,
                   "--split-name", name], log=ctx.stage_dir / f"{name}_pred_eval.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        return {int(r["view_id"]): {"cost": float(r["pred_cost"]), "degenerate": int(r["degenerate"])} for r in csv.DictReader(f)}


# -- stages -----------------------------------------------------------------------------

def labels() -> Stage:
    """Deep axis labels on the dataset's own poses, tied plane for plane to the engine labeler's
    depth-3 trees, which also give nosp_pred_eval its --hier."""
    def fn(ctx: Context):
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        count = int(prov["record_count"])  # the tool refuses a dataset whose records and poses disagree
        deep = ctx.stage_dir / "deep_labels.csv"
        fc.run([_tool(), "label", "--dataset", ds, "--out", deep, "--levels", str(CFG.max_levels)],
               log=ctx.stage_dir / "deep_labels.log")
        hier = ctx.stage_dir / "axis.hier"
        fc.run([S.require_binary(T.AXIS_LABELS, "multi-level-mixed-family-labels"), "--mesh", prov["mesh_path"], "--out", hier,
                "--views", str(count), "--rays", str(prov["ray_grid"]), "--seed", str(ctx.p["datagen_seed"]),
                "--max-depth", "3", "--families", "axis", "--dataset", ds], log=ctx.stage_dir / "axis.log")
        rows = T.read_tree_rows(deep)
        ctx.metrics["labels_checked_against_hier"] = float(T.assert_deep_extends_hier(rows, T.hier_rows(hier, range(count))))
        treeless = sorted(set(range(count)) - {int(r[0]) for r in rows})
        if treeless:
            raise fc.StepFailed(f"views {treeless[:8]} have no label split, so the oracle has no tree to collapse there")
        return {"deep_labels": str(deep), "hier": str(hier), "view_count": count}
    return Stage("labels", fn, "x39_adaptive_tree label, four levels; nodes 0..6 checked against nosp_hier_datagen")


def precheck() -> Stage:
    """Rule 4: is there a stop policy worth learning? The whole view is traced once per rooted
    shape, and the gain is measured on training views only. The same table gives the stop
    labels. A quick run reports the gain and continues, since it has to prove the wiring of the
    stages after this one."""
    def fn(ctx: Context):
        max_splits = max(T.splits_for_cap(c) for c in CFG.node_caps)
        masks = SL.enumerate_masks(CFG.max_levels, max_splits)
        masks_file = ctx.stage_dir / "masks.txt"
        SL.write_masks(masks_file, masks)
        table_file = ctx.stage_dir / "collapse.csv"
        fc.run([_tool(), "collapse", "--dataset", ctx.out["dataset"], "--rows", ctx.out["deep_labels"], "--masks", masks_file,
                "--out", table_file], log=ctx.stage_dir / "collapse.log")
        table = SL.read_table(table_file)
        train, heldout = _split(ctx)
        lines = [f"# {ctx.idea.name} - pre-check ({ctx.mode} run)", "", f"dataset: `{ctx.out['dataset']}`  ",
                 f"training views: {len(train)}, shapes traced per view: {len(masks)}  ", "",
                 "| node cap | splits | fixed-depth shape | oracle gain over it, training views |", "|---:|---:|---:|---:|"]
        gains = {}
        for cap in CFG.node_caps:
            fixed = SL.full_mask(T.fixed_levels_for_cap(cap))
            gains[cap] = SL.oracle_gain_pct(table, train, T.splits_for_cap(cap), fixed)
            ctx.metrics[f"precheck_oracle_gain_pct_cap{cap}"] = round(gains[cap], 4)
            lines.append(f"| {cap} | {T.splits_for_cap(cap)} | {fixed} | {gains[cap]:.3f} % |")
        gain = gains[CFG.gate_node_cap]
        lines += ["", f"**Oracle stop policy gain at a cap of {CFG.gate_node_cap} nodes: {gain:.3f} % "
                      f"(required >= {CFG.precheck_min_gain_pct} %).**", ""]
        (ctx.stage_dir / "precheck.md").write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        if gain < CFG.precheck_min_gain_pct and ctx.p["precheck_stops"]:
            raise GateFailed(f"nothing to learn: oracle stop policy gain {gain:.3f} % < {CFG.precheck_min_gain_pct} % at a "
                             f"node cap of {CFG.gate_node_cap} on training views; {PROVISIONAL}",
                             {"precheck_oracle_gain_pct": round(gain, 4)})
        # Held-out views stay out of training: their oracle is only a reported ceiling.
        oracle = {str(c): {str(v): SL.oracle_mask(table[v], T.splits_for_cap(c)) for v in train} for c in CFG.node_caps}
        ceiling = {str(c): {str(v): table[v][SL.oracle_mask(table[v], T.splits_for_cap(c))] for v in heldout} for c in CFG.node_caps}
        return {"train_oracle_masks": oracle, "heldout_oracle_costs": ceiling}
    return Stage("precheck", fn, f"oracle stop policy gain >= {CFG.precheck_min_gain_pct} % at a node cap of "
                                 f"{CFG.gate_node_cap} on training views (rule 4)")


def train_models() -> Stage:
    """Per seed: the fixed-depth control and the adaptive step, on the same training views."""
    def fn(ctx: Context):
        if TR.torch is None:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        dataset = Path(ctx.out["dataset"])
        train, _ = _split(ctx)
        rows = [r for r in _rows(ctx) if int(r[0]) in set(train)]
        walked = _walker(ctx)(rows, train, "deep_labels")
        fixed = TR.fixed_batch(walked, rows, max(T.fixed_levels_for_cap(c) for c in CFG.node_caps))
        masks = {int(c): {int(v): int(m) for v, m in by_view.items()} for c, by_view in ctx.out["train_oracle_masks"].items()}
        adaptive = TR.adaptive_batch(walked, rows, masks, CFG.max_levels)
        ctx.metrics["stop_label_rate"] = round(float(adaptive.stop[adaptive.decide].mean()), 4)
        models: Dict[str, Dict[str, str]] = {}
        for seed in ctx.p["seeds"]:
            seed_dir = ctx.stage_dir / f"seed{seed}"
            info_f = TR.train_step_model(fixed, seed=seed, epochs=ctx.p["epochs"], out_dir=seed_dir / "fixed", dataset=dataset, budget=False)
            info_a = TR.train_step_model(adaptive, seed=seed, epochs=ctx.p["epochs"], out_dir=seed_dir / "adaptive", dataset=dataset, budget=True)
            for name, info in (("fixed", info_f), ("adaptive", info_a)):
                print(f"seed {seed} {name}: loss {info['first_loss']:.4f} -> {info['final_loss']:.4f} on {info['rows']} rows")
            models[str(seed)] = {"fixed": info_f["onnx"], "adaptive": info_a["onnx"]}
        return {"step_models": models}
    return Stage("train", fn, "per seed: fixed-depth control and adaptive step (budget input, stop head)")


def predict() -> Stage:
    """Run the deployed graphs on the held-out views: one rollout per arm, cap and seed."""
    def fn(ctx: Context):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                             "cannot be run (rule 9: no stand-in predictions)")
        _, heldout = _split(ctx)
        walk = _walker(ctx)
        dataset_sha = po.sha256_file(Path(ctx.out["dataset"]))
        rollouts: Dict[str, Dict[str, Dict]] = {}
        for seed in ctx.p["seeds"]:
            model = ctx.out["step_models"][str(seed)]
            for path in model.values():
                if po.train_dataset_sha(Path(path)) != dataset_sha:
                    raise fc.StepFailed(f"{path} was not trained on {ctx.out['dataset']}")
            fixed, adaptive = TR.StepSession(Path(model["fixed"])), TR.StepSession(Path(model["adaptive"]))
            for cap in CFG.node_caps:
                arms = {
                    f"fixed_cap{cap}": (TR.predict_fixed(heldout, fixed, T.fixed_levels_for_cap(cap), walk, f"fixed{cap}_seed{seed}"), model["fixed"]),
                    f"adaptive_cap{cap}": (TR.expand_views(heldout, adaptive, cap, CFG.max_levels, walk, f"adaptive{cap}_seed{seed}"), model["adaptive"]),
                }
                for arm, (trees, graph) in arms.items():
                    rows = T.trees_to_rows(trees)
                    T.assert_within_cap(rows, cap)
                    rollouts.setdefault(arm, {})[str(seed)] = {"rows": rows, "graph": graph}
        path = ctx.stage_dir / "rollouts.json"
        path.write_text(json.dumps(rollouts), encoding="utf-8")
        return {"rollouts": str(path)}
    return Stage("predict", fn, "autoregressive rollout of every arm's deployed graph on the held-out views")


def _rollouts(ctx: Context) -> Dict:
    return json.loads(Path(ctx.out["rollouts"]).read_text(encoding="utf-8"))


def score() -> Stage:
    """Fairness (plan Stage 3 Item 4): every arm, same tool, same views and rays, same Ct and Ci
    (the dataset's). nosp_pred_eval cannot hold a depth-4 tree, so the scorer is this idea's tool
    on the same kernel, and every view nosp_pred_eval can hold must get its number: a difference
    here ends the flow."""
    def fn(ctx: Context):
        sha = po.sha256_file(Path(ctx.out["dataset"]))
        tool = _tool()
        results: Dict[str, Dict[str, Dict]] = {}
        provenance = []
        checked = 0
        for arm, by_seed in _rollouts(ctx).items():
            for seed, roll in by_seed.items():
                name = f"{arm}_seed{seed}"
                csv_path = ctx.stage_dir / f"{name}.csv"
                prov = po.write_predictions_csv(csv_path, "tree", roll["rows"], onnx=Path(roll["graph"]),
                                                model_sha256=po.sha256_file(Path(roll["graph"])), train_sha256=sha, eval_sha256=sha)
                provenance.append(prov.__dict__)
                out = ctx.stage_dir / f"{name}_views.csv"
                fc.run([tool, "score", "--dataset", ctx.out["dataset"], "--rows", csv_path, "--out", out],
                       log=ctx.stage_dir / f"{name}.log")
                views = T.read_score_csv(out)
                deep = {int(r[0]) for r in roll["rows"] if int(r[1]) >= 7}
                shallow = [r for r in roll["rows"] if int(r[0]) not in deep]
                if shallow:
                    for view, theirs in _pred_eval(ctx, name, shallow).items():
                        mine = views[view]
                        if abs(mine["cost"] - theirs["cost"]) > SCORER_REL_TOL * theirs["cost"] or \
                                (mine["refused"] > 0) != (theirs["degenerate"] > 0):
                            raise fc.StepFailed(f"{name} view {view}: x39 scored {mine}, nosp_pred_eval {theirs}")
                        checked += 1
                results.setdefault(arm, {})[seed] = {str(v): c for v, c in views.items()}
        ctx.metrics["scorer_views_checked_against_pred_eval"] = float(checked)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(results), encoding="utf-8")
        return {"scores": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "x39_adaptive_tree score on every arm and seed, checked against nosp_pred_eval where it can hold the tree")


def parity() -> Stage:
    """Plan Stage 3 Item 4: the built trees against an all-triangles loop on a ray sample. A
    mismatch means the tree loses triangles, so nothing measured on it counts: ERROR."""
    def fn(ctx: Context):
        tool = _tool()
        rays = hits = mismatches = 0
        for arm, by_seed in _rollouts(ctx).items():
            for seed, roll in by_seed.items():
                csv_path = ctx.stage_dir / f"{arm}_seed{seed}.csv"
                T.write_rows(csv_path, roll["rows"])
                proc = fc.run([tool, "parity", "--dataset", ctx.out["dataset"], "--rows", csv_path,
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
        rollouts = _rollouts(ctx)
        _, heldout_list = _split(ctx)
        heldout = {str(v) for v in heldout_list}

        def views(arm: str, seed: str) -> Dict[int, Dict[str, float]]:
            got = scores[arm][seed]
            if set(got) != heldout:
                raise fc.StepFailed(f"{arm} seed {seed} was not scored on exactly the held-out views")
            return {int(v): c for v, c in got.items()}

        def cost(arm: str, seed: str) -> Dict[int, float]:
            return {v: c["cost"] for v, c in views(arm, seed).items()}

        def mean(values) -> float:
            values = list(values)
            return float(sum(values) / len(values))

        gate_cap = CFG.gate_node_cap
        rows, table = [], []
        for seed in (str(s) for s in ctx.p["seeds"]):
            for cap in CFG.node_caps:
                fixed_arm, adaptive_arm = f"fixed_cap{cap}", f"adaptive_cap{cap}"
                ratio = T.pooled_ratio(cost(adaptive_arm, seed), cost(fixed_arm, seed))
                ceiling = {int(v): c for v, c in ctx.out["heldout_oracle_costs"][str(cap)].items()}
                oracle_ratio = T.pooled_ratio(ceiling, cost(fixed_arm, seed))
                nodes = T.pooled_ratio({v: c["bvh_nodes"] for v, c in views(adaptive_arm, seed).items()},
                                       {v: c["bvh_nodes"] for v, c in views(fixed_arm, seed).items()})
                used = {a: mean(T.splits_by_view(rollouts[a][seed]["rows"]).values()) for a in (fixed_arm, adaptive_arm)}
                deep = sum(1 for v in {int(r[0]) for r in rollouts[adaptive_arm][seed]["rows"] if int(r[1]) >= 7})
                # A no-split row is a tree that stopped at its root: the resolver refuses it, the model chose it.
                refused = [sum(c["refused"] for c in views(a, seed).values())
                           - sum(1 for r in rollouts[a][seed]["rows"] if T.is_no_split(r)) for a in (fixed_arm, adaptive_arm)]
                ctx.metrics[f"ratio_vs_fixed_depth_cap{cap}_seed{seed}"] = round(ratio, 5)
                ctx.metrics[f"label_oracle_vs_fixed_cap{cap}_seed{seed}"] = round(oracle_ratio, 5)
                ctx.metrics[f"bvh_nodes_ratio_cap{cap}_seed{seed}"] = round(nodes, 5)
                ctx.metrics[f"adaptive_mean_splits_cap{cap}_seed{seed}"] = round(used[adaptive_arm], 3)
                ctx.metrics[f"fixed_mean_splits_cap{cap}_seed{seed}"] = round(used[fixed_arm], 3)
                ctx.metrics[f"adaptive_views_past_depth3_cap{cap}_seed{seed}"] = float(deep)
                if cap == gate_cap:
                    rows.append({"unit": f"seed {seed}", "ratio_vs_fixed_depth": ratio})
                table.append(f"| {seed} | {cap}{' (GATE)' if cap == gate_cap else ''} | {ratio:.5f} | {oracle_ratio:.5f} | "
                             f"{used[fixed_arm]:.2f} / {used[adaptive_arm]:.2f} | {deep} | {nodes:.5f} | "
                             f"{refused[0]} / {refused[1]} |")
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["seeds"]))
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"held-out views: {len(heldout)}, node caps: {list(CFG.node_caps)}, levels up to {CFG.max_levels}  ",
                 f"gate: {GATE}  ", f"The gate reads the cap of {gate_cap} nodes. {PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 "| seed | node cap | adaptive / fixed | best label shape per view / fixed | mean splits fixed / adaptive | "
                 "views past depth 3 | whole-BVH nodes adaptive / fixed | refused splits fixed / adaptive |",
                 "|---:|---:|---:|---:|---:|---:|---:|---:|", *table, "",
                 "Only the gate row decides; the rest is reported. A cap counts the nodes of the predicted tree. Below "
                 "it both arms build with SAH, and that is what the whole-BVH column measures.", ""]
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
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=2, views_holdout=6, precheck_stops=False,
                   parity_views=2, parity_samples=64),
    ),
    stages=[S.datagen(), labels(), precheck(), train_models(), predict(), score(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
