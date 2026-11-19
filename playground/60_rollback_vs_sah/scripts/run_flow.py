"""
Idea 60 - CONFIRMATION of idea 43 against SAH (passing-ideas review 2026-11-07, owner round 7;
gate in .ignore/owner_decisions.md "Round 7 confirmation-idea gates" item 2, declared before any
code or run). Idea 43 passed learned / no-rollback <= 0.99, but its baseline costs 1.027-1.030 x
SAH and a fixed "collapse the root" rule (the SAH tree) also passes. Changes vs idea 43, nothing
else: the gate's baseline is the SAH tree nosp_pred_eval rebuilds on the same views and rays;
1024 views with 256 held out (was 240 / 60); 120 epochs (idea 09's setting, as in 43 since the
review). learned / no-rollback and SAH / no-rollback (the fixed rule) are reported, not gated.
Plan: .ignore/implementation/plan_passing_ideas_confirmations.md. Idea 43 is untouched.

Idea 43 - recursive node-wise rollback, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_recursive_node_wise_rollback.md

Idea 09's model and its depth-3 tree, with predicted splits discarded where that lowers the whole
view's cost. All arms come from one model per seed and are scored by nosp_pred_eval tree mode on the
same held-out views and rays:

    no_rollback   the model's own tree (the control)
    oracle        deepest first, a collapse stays only if the traced whole-view cost falls: offline only
    learned       a head trained on the oracle's decisions collapses nodes with no ray traced (the gate's arm)

A collapse hands the subtree to SAH: every tool here builds SAH below the rows it is given, so a node
cannot be kept as a leaf holding all its triangles (see the README).

Every number is measured (rule 9). The pre-check traces the training views before the head trains,
and the flow ends FAIL when rollback has nothing to teach it.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import json
import pickle
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import rollback_oracle as O  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_rollback as TR  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG = O.load_config()

GATE = "for every seed: pooled learned-rollback cost / pooled SAH cost at depth 3 on the held-out views <= 0.99"

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_sah", "<=", CFG.gate_max_ratio),),
    quantifier_phrase="for every seed:",
    min_units=3, baseline="the SAH tree nosp_pred_eval rebuilds on the same views and rays", baseline_nested=True,
    model_scored=True, min_seeds_full=3,
    notes="pooled nosp_pred_eval pred_cost over the held-out views, learned arm / pooled sah_cost_rebuilt; collapsing "
          "the root yields the SAH tree, so SAH is still reachable by the arm (owner_decisions.md round 7 gates, item 2)")

PROVISIONAL = "gate declared under owner round 7 (owner_decisions.md, round 7 confirmation-idea gates, item 2)"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
MATCH_TOLERANCE = 1e-5  # relative: the same tree's cost from two tools


# -- helpers --------------------------------------------------------------------------

def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], graph: str):
    """Fingerprinted tree CSV -> nosp_pred_eval. Returns ({view: pred_cost}, degenerate views,
    provenance). The tool's own eta gate decides nothing here, so no --required-eta is passed."""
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
        views = list(csv.DictReader(f))
    return ({int(r["view_id"]): float(r["pred_cost"]) for r in views}, sum(int(r["degenerate"]) > 0 for r in views), prov)


def _sah_costs(ctx: Context, name: str) -> Dict[int, float]:
    """The SAH tree nosp_pred_eval rebuilt on the same views and rays as arm `name` (the gate's baseline)."""
    with open(ctx.stage_dir / f"{name}_views.csv", newline="", encoding="utf-8") as f:
        return {int(r["view_id"]): float(r["sah_cost_rebuilt"]) for r in csv.DictReader(f)}


def _collapse_exe():
    return S.require_binary(O.COLLAPSE_TOOL, "recursive-node-wise-adaptive-depth")


def _walk_exe():
    return S.require_binary(O.TREE_TOOL, "recursive-node-wise-with-view-selection")


def _load_trees(ctx: Context) -> Dict[str, Dict[str, Dict[int, Tuple[O.Tree, object]]]]:
    with open(ctx.out["trees"], "rb") as f:
        return pickle.load(f)


def _same_views(got: Mapping[int, float], views: Sequence[int], name: str) -> None:
    if set(got) != set(views):
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ set(views))[:8]}")


def _check_agrees(name: str, view: int, scored: float, traced: float) -> None:
    """One tree, two tools. A difference means a table was read for the wrong tree, or the tools no
    longer build the same BVH, and then the oracle's choices would not be what the arm is scored on."""
    if abs(scored - traced) > MATCH_TOLERANCE * max(abs(traced), 1.0):
        raise fc.StepFailed(f"{name} view {view}: nosp_pred_eval {scored}, x39_adaptive_tree collapse {traced}")


def _fired_by_depth(results: Sequence[O.OracleResult]) -> List[int]:
    """Collapses that stayed, per tree level."""
    out = [0] * CFG.levels
    for result in results:
        for node in result.fired:
            out[O.depth_of(node)] += 1
    return out


# -- stages -----------------------------------------------------------------------------

def labels() -> Stage:
    """Idea 09's label trees, on the poses of the dataset nosp_pred_eval scores against. The tool
    is given that dataset and checks its poses against the orbit it labels."""
    def fn(ctx: Context):
        ds = Path(ctx.out["dataset"])
        prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
        if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
            raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        hier = ctx.stage_dir / "trees.hier"
        fc.run([S.require_binary(O.AXIS_LABELS, "recursive-node-wise-predictor"), "--mesh", prov["mesh_path"], "--out", hier,
                "--views", str(int(prov["record_count"])), "--rays", str(prov["ray_grid"]), "--seed", str(ctx.p["datagen_seed"]),
                "--max-depth", str(CFG.levels), "--dataset", ds], log=ctx.stage_dir / "hier_datagen.log")
        return {"hier": str(hier), "mesh": str(prov["mesh_path"])}
    return Stage("labels", fn, "nosp_hier_datagen: idea 09's depth-3 label trees, on the dataset's poses")


def train() -> Stage:
    """Idea 09's recipe, unchanged, by its own script. The dataset's fingerprint is stamped
    afterwards, because this flow refuses to score a model not tied to its dataset."""
    def fn(ctx: Context):
        try:
            import onnx  # noqa: F401
            import onnxruntime  # noqa: F401
            import torch  # noqa: F401
        except ImportError as exc:
            raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")
        from onnx_provenance import provenance_for_dataset, stamp_onnx

        models: Dict[str, str] = {}
        split = None
        hier_sha = po.sha256_file(Path(ctx.out["hier"]))
        for seed in ctx.p["seeds"]:
            out_dir = ctx.stage_dir / f"seed{seed}"
            fc.run([fc.PY, fc.TRAINING / "train_recursive_predictor.py", "--hier", ctx.out["hier"], "--mesh", ctx.out["mesh"],
                    "--out-dir", out_dir, "--seed", str(seed), "--epochs", str(ctx.p["epochs"]),
                    "--views-holdout", str(ctx.p["views_holdout"]), "--device", "cpu"],
                   log=ctx.stage_dir / f"train_seed{seed}.log")
            run = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
            if run["hier_sha256"] != hier_sha:
                raise fc.StepFailed(f"seed {seed} did not train on {ctx.out['hier']}")
            if int(run["split_seed"]) != CFG.split_seed:
                raise fc.StepFailed(f"the trainer's split seed is {run['split_seed']}; configs/rollback.json records {CFG.split_seed}")
            this_split = (run["train_view_indices"], run["holdout_view_indices"])
            if split is not None and this_split != split:
                raise fc.StepFailed(f"seed {seed} split the views differently from the seed before it")
            split = this_split
            metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
            ctx.metrics[f"holdout_axis_accuracy_seed{seed}"] = round(float(metrics["best_holdout_axis_accuracy"]), 5)
            graph = out_dir / "model.onnx"
            stamp_onnx(graph, provenance_for_dataset(ctx.out["dataset"]))
            models[str(seed)] = str(graph)
        return {"models": models, "train_views": split[0], "heldout": split[1]}
    return Stage("train", fn, "train_recursive_predictor.py per seed: idea 09's recipe, on the training views")


def rollouts() -> Stage:
    """Every view's depth-3 tree per seed. The oracle reads the training trees for the head and the
    held-out trees for its arm, and all arms of a seed start from the same tree."""
    def fn(ctx: Context):
        walk = O.tree_walker(_walk_exe(), Path(ctx.out["dataset"]), ctx.stage_dir / "walks")
        dataset_sha = po.sha256_file(Path(ctx.out["dataset"]))
        out: Dict[str, Dict[str, Dict[int, Tuple[O.Tree, object]]]] = {}
        for seed, graph in ctx.out["models"].items():
            if po.train_dataset_sha(Path(graph)) != dataset_sha:
                raise fc.StepFailed(f"{graph} is not bound to {ctx.out['dataset']}")
            step = TR.StepSession(Path(graph))
            out[seed] = {"train": TR.rollout(ctx.out["train_views"], step, CFG.levels, walk, f"seed{seed}_train"),
                         "heldout": TR.rollout(ctx.out["heldout"], step, CFG.levels, walk, f"seed{seed}_heldout")}
        path = ctx.stage_dir / "trees.pkl"
        with open(path, "wb") as f:
            pickle.dump(out, f)
        return {"trees": str(path)}
    return Stage("rollouts", fn, "autoregressive depth-3 trees of the deployed graph, on training and held-out views")


def precheck() -> Stage:
    """Plan Stage 2 Items 1 and 2: the firing rate and the oracle's gain on training views, before the
    head trains. Both read the gate's quantifier: every seed must clear both, or the flow ends FAIL
    "nothing to learn". A quick run reports them and continues, since it has to prove the stages after
    this one."""
    def fn(ctx: Context):
        trees = _load_trees(ctx)
        provenance = []
        decisions: Dict[str, Dict[int, O.OracleResult]] = {}
        lines, misses = [], []
        for seed in (str(s) for s in ctx.p["seeds"]):
            by_view = trees[seed]["train"]
            raw = {view: tree for view, (tree, _) in by_view.items()}
            base, _, prov = _score(ctx, f"seed{seed}_train_no_rollback", O.rows_of(raw.values()), ctx.out["models"][seed])
            _same_views(base, ctx.out["train_views"], f"seed {seed} train")
            provenance.append(prov.__dict__)
            clean = {view: O.effective(tree) for view, tree in raw.items()}
            table = O.collapse_table(_collapse_exe(), Path(ctx.out["dataset"]), clean.values(), ctx.stage_dir / "collapse", f"seed{seed}_train")
            results = O.run_oracle(clean, table)
            for view, tree in clean.items():
                if tree.splits:
                    _check_agrees(f"seed {seed} train", view, base[view], table[view][tree.mask])
            decisions[seed] = results
            fired, tested = O.firing_rate(results.values())
            rate = fired / tested if tested else 0.0
            kept = {view: (result.cost if result.cost is not None else base[view]) for view, result in results.items()}
            gain = 1.0 - O.pooled_ratio(kept, base)
            ctx.metrics[f"firing_rate_seed{seed}"] = round(rate, 5)
            ctx.metrics[f"oracle_gain_seed{seed}"] = round(gain, 5)
            depths = " / ".join(str(count) for count in _fired_by_depth(list(results.values())))
            lines.append(f"| {seed} | {fired} / {tested} | {rate:.5f} | {gain:.5f} | {depths} |")
            if rate < CFG.min_firing_rate or gain < CFG.min_oracle_gain:
                misses.append(f"seed {seed} firing {rate:.5f}, gain {gain:.5f}")
        report = [f"# {ctx.idea.name} - pre-check ({ctx.mode} run)", "", f"dataset: `{ctx.out['dataset']}`  ",
                  f"training views: {len(ctx.out['train_views'])}, depth {CFG.levels}  ", "",
                  "| seed | collapses kept / internal nodes tested | firing rate | oracle gain | kept at depth 0 / 1 / 2 |",
                  "|---:|---:|---:|---:|---:|", *lines, "",
                  f"**Every seed must reach a firing rate of {CFG.min_firing_rate} and an oracle gain of {CFG.min_oracle_gain}.** "
                  "These trees come from the views their model trained on, and each test retraces the whole view with that "
                  "subtree handed to SAH.", ""]
        (ctx.stage_dir / "precheck.md").write_text("\n".join(report), encoding="utf-8")
        print("\n".join(report))
        if misses and ctx.p["precheck_stops"]:
            raise GateFailed(f"nothing to learn: {'; '.join(misses)}; {PROVISIONAL}",
                             {k: v for k, v in ctx.metrics.items() if k.startswith(("firing_rate", "oracle_gain"))})
        path = ctx.stage_dir / "decisions.pkl"
        with open(path, "wb") as f:
            pickle.dump(decisions, f)
        return {"decisions": str(path), "prediction_provenance": provenance}
    return Stage("precheck", fn, f"firing rate >= {CFG.min_firing_rate} and oracle gain >= {CFG.min_oracle_gain} on training views, every seed (plan 5.1, rule 4)")


def train_heads() -> Stage:
    """Plan Stage 2 Item 3: the rollback head per seed, from the oracle's decisions on training views."""
    def fn(ctx: Context):
        if TR.torch is None:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        trees = _load_trees(ctx)
        with open(ctx.out["decisions"], "rb") as f:
            decisions = pickle.load(f)
        heads: Dict[str, str] = {}
        for seed in (str(s) for s in ctx.p["seeds"]):
            by_view = trees[seed]["train"]
            x, y = TR.collect_training_rows({v: O.effective(t) for v, (t, _) in by_view.items()}, {v: r for v, (_, r) in by_view.items()},
                                            {v: result.fired for v, result in decisions[seed].items()},
                                            TR.StepSession(Path(ctx.out["models"][seed])))
            info = TR.train_head(x, y, seed=int(seed), epochs=ctx.p["head_epochs"], hidden=CFG.head_hidden,
                                 learning_rate=CFG.head_learning_rate, out_dir=ctx.stage_dir / f"seed{seed}", dataset=Path(ctx.out["dataset"]))
            print(f"seed {seed} head: loss {info['first_loss']:.4f} -> {info['final_loss']:.4f} on {info['rows']} rows, {info['positives']} positive")
            ctx.metrics[f"head_final_loss_seed{seed}"] = round(float(info["final_loss"]), 5)
            heads[seed] = str(info["onnx"])
        return {"heads": heads}
    return Stage("train_heads", fn, "RollbackHead per seed on the oracle's decisions; no ray traced at inference")


def score_arms() -> Stage:
    """Plan Stage 2 Item 4: the three arms at depth 3 on the held-out views, one tool, same rays. The
    oracle's table also holds every tree the head can reach, so each arm's cost is checked against it."""
    def fn(ctx: Context):
        trees = _load_trees(ctx)
        heldout = ctx.out["heldout"]
        provenance = list(ctx.out["prediction_provenance"])
        results: Dict[str, Dict] = {}
        for seed in (str(s) for s in ctx.p["seeds"]):
            graph, head_graph = ctx.out["models"][seed], ctx.out["heads"][seed]
            step, head = TR.StepSession(Path(graph)), TR.HeadSession(Path(head_graph))
            by_view = trees[seed]["heldout"]
            raw = {view: tree for view, (tree, _) in by_view.items()}
            clean = {view: O.effective(tree) for view, tree in raw.items()}
            table = O.collapse_table(_collapse_exe(), Path(ctx.out["dataset"]), clean.values(), ctx.stage_dir / "collapse", f"seed{seed}_heldout")
            oracle = O.run_oracle(clean, table)
            learned, learned_fired = {}, {}
            for view, (_, records) in by_view.items():
                learned[view], learned_fired[view] = TR.learned_rollback(clean[view], records, step, head, CFG.head_threshold)
            arms = {"no_rollback": (list(raw.values()), graph),
                    "oracle": ([r.tree for r in oracle.values()], graph),
                    "learned": (list(learned.values()), head_graph)}
            scored: Dict[str, Dict] = {}
            for name, (chosen, onnx) in arms.items():
                rows = O.rows_of(chosen)
                costs, degenerate, prov = _score(ctx, f"seed{seed}_{name}", rows, onnx)
                _same_views(costs, heldout, f"seed {seed} {name}")
                provenance.append(prov.__dict__)
                for tree in chosen:
                    if clean[tree.view].splits:
                        _check_agrees(f"seed {seed} {name}", tree.view, costs[tree.view], table[tree.view][O.effective(tree).mask])
                sah = _sah_costs(ctx, f"seed{seed}_{name}")
                _same_views(sah, heldout, f"seed {seed} {name} SAH")
                scored[name] = {"rows": rows, "degenerate": degenerate, "costs": {str(v): c for v, c in costs.items()},
                                "sah": {str(v): c for v, c in sah.items()},
                                "changed": sum(O.effective(t).mask != clean[t.view].mask for t in chosen)}
            if any(scored[n]["sah"] != scored["no_rollback"]["sah"] for n in scored):
                raise fc.StepFailed(f"seed {seed}: the arms were not scored against the same SAH trees")
            oracle_fired, tested = O.firing_rate(oracle.values())
            learned_total = sum(len(f) for f in learned_fired.values())
            agree = sum(len(set(learned_fired[v]) & set(oracle[v].fired)) for v in by_view)
            results[seed] = {"arms": scored, "tested": tested, "oracle_fired": oracle_fired, "learned_fired": learned_total, "both_fired": agree}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(results), encoding="utf-8")
        return {"arms": str(path), "prediction_provenance": provenance}
    return Stage("score_arms", fn, "no-rollback, oracle and learned arms: nosp_pred_eval tree mode on the same views and rays")


def parity() -> Stage:
    """Plan Stage 3 Items 1 and 4: every arm's built trees against an all-triangles loop on a ray
    sample, by idea 38's tool, and each walked tree's leaves holding exactly its root's triangles. A
    mismatch means a tree loses triangles, so nothing measured on it counts: ERROR."""
    def fn(ctx: Context):
        exe = _walk_exe()
        walk = O.tree_walker(exe, Path(ctx.out["dataset"]), ctx.stage_dir / "walks")
        rays = hits = mismatches = 0
        for seed, scored in json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8")).items():
            for name, arm in scored["arms"].items():
                csv_path = ctx.stage_dir / f"seed{seed}_{name}.csv"
                O.write_rows(csv_path, arm["rows"])
                proc = fc.run([exe, "parity", "--dataset", ctx.out["dataset"], "--rows", csv_path,
                               "--max-views", str(ctx.p["parity_views"]), "--samples", str(ctx.p["parity_samples"])],
                              log=ctx.stage_dir / f"seed{seed}_{name}.log")
                fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
                rays += int(fields["rays"])
                hits += int(fields["hits"])
                mismatches += int(fields["mismatches"])
                for view, records in walk(arm["rows"], ctx.out["heldout"], f"seed{seed}_{name}").items():
                    if not O.leaves_cover_root(records):
                        raise fc.StepFailed(f"seed {seed} {name} view {view}: the leaves do not hold the root's triangles")
        if not hits:
            raise fc.StepFailed("the parity sample hit no triangle, so it checked nothing")
        ctx.metrics["parity_rays"] = float(rays)
        ctx.metrics["parity_hits"] = float(hits)
        ctx.metrics["parity_mismatches"] = float(mismatches)  # any mismatch has already ended the flow
        return {}
    return Stage("parity", fn, "every arm's built trees vs an all-triangles loop on a ray sample; triangles conserved")


def summary() -> Stage:
    def fn(ctx: Context):
        scored = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        rows, table = [], []
        for seed in (str(s) for s in ctx.p["seeds"]):
            one = scored[seed]
            arms = one["arms"]
            control = {int(v): c for v, c in arms["no_rollback"]["costs"].items()}
            sah = {int(v): c for v, c in arms["no_rollback"]["sah"].items()}
            ratio = {n: O.pooled_ratio({int(v): c for v, c in arms[n]["costs"].items()}, control) for n in ("oracle", "learned")}
            vs_sah = O.pooled_ratio({int(v): c for v, c in arms["learned"]["costs"].items()}, sah)
            rows.append({"unit": f"seed {seed}", "ratio_vs_sah": vs_sah})
            ctx.metrics[f"ratio_vs_sah_seed{seed}"] = round(vs_sah, 5)
            ctx.metrics[f"sah_vs_no_rollback_seed{seed}"] = round(O.pooled_ratio(sah, control), 5)  # the fixed collapse-the-root rule
            ctx.metrics[f"ratio_vs_no_rollback_seed{seed}"] = round(ratio["learned"], 5)
            ctx.metrics[f"oracle_vs_no_rollback_seed{seed}"] = round(ratio["oracle"], 5)
            ctx.metrics[f"heldout_oracle_firing_seed{seed}"] = round(one["oracle_fired"] / one["tested"], 5) if one["tested"] else 0.0
            ctx.metrics[f"heldout_head_firing_seed{seed}"] = round(one["learned_fired"] / one["tested"], 5) if one["tested"] else 0.0
            degenerate = " / ".join(str(arms[n]["degenerate"]) for n in O.ARMS)
            changed = " / ".join(str(arms[n]["changed"]) for n in ("oracle", "learned"))
            table.append(f"| {seed} | {vs_sah:.5f} | {ratio['learned']:.5f} | {O.pooled_ratio(sah, control):.5f} | {ratio['oracle']:.5f} | {one['tested']} | {one['oracle_fired']} | "
                         f"{one['learned_fired']} | {one['both_fired']} | {changed} | {degenerate} |")
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["seeds"]))
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"held-out views: {len(ctx.out['heldout'])}, tree levels: {CFG.levels}  ", f"gate: {GATE}  ",
                 f"{PROVISIONAL}.", "", f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**", "",
                 "| seed | learned / SAH (GATE) | learned / no rollback | SAH / no rollback (fixed collapse-the-root rule) | oracle / no rollback | internal nodes | oracle fired | head fired | "
                 "both fired | views changed (oracle / learned) | degenerate views (no rollback / oracle / learned) |",
                 "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|", *table, "",
                 "Only learned / SAH decides (SAH as nosp_pred_eval rebuilds it on the same views and rays). learned / no rollback is idea 43's criterion, reported."
                 "  The oracle traces every collapse on the rays it is scored on, so it is "
                 "offline only and cannot lose. A collapse hands the subtree to SAH; it does not make a leaf of the node. "
                 "A view is degenerate when a split was refused or it has none left: SAH from that node down.", ""]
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
        common=dict(shells=None, datagen_seed=1337, seeds=[1337, 7, 42], config=json.loads(O.CONFIG.read_text(encoding="utf-8"))),
        # Views, rays, epochs and held-out views are the control's (idea 09; 120 epochs since
        # 2026-11-05, tests/test_rollback_flow.py checks it).
        full=dict(views=1024, rays=64, epochs=120, views_holdout=256, head_epochs=500, precheck_stops=True,
                  parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=4, views_holdout=6, head_epochs=20, precheck_stops=False,
                   parity_views=2, parity_samples=64),
    ),
    stages=[S.datagen(), labels(), train(), rollouts(), precheck(), train_heads(), score_arms(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
