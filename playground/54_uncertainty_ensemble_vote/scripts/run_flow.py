"""
Idea 54 - uncertainty ensemble vote, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_uncertainty_ensemble_vote.md

Nine models of idea 09's recipe form 3 disjoint ensembles of 3. Inside an ensemble the members vote at
every node of one shared tree, and where they disagree the node takes its split from the exact sweep.
Every arm is scored by nosp_pred_eval tree mode on the same held-out views and rays, at the same depth,
with SAH below the predicted levels:

    member      each member's own tree (the gate's baseline, as the mean over the ensemble's members)
    vote        the shared voted tree, no sweep (reported: what averaging alone gives)
    vote_sweep  the voted tree with the sweep at disagreeing nodes (the gate's arm)
    heuristic   the longest axis at t = 0.5 at every node (the gate's second baseline)

Every number is measured (rule 9). The threshold comes from a calibration fold of the held-out views,
which is not scored for the gate. nosp_pred_eval also traces the SAH tree of every view, so each arm's
cost against SAH is in the report and the verdict: the gate does not compare against SAH, and passing
it does not mean beating SAH.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import vote_tree as V  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

H = V.H  # idea 47's train_hybrid: the walk, the rollout and the rows, called unchanged

CFG = V.load_config()

GATE = ("for every ensemble: pooled vote-plus-sweep cost / pooled mean member cost on the held-out views <= 0.99, "
        "pooled vote-plus-sweep cost / pooled depth-2 heuristic cost < 1.0, and exact-sweep rate <= 0.2 of nodes")

GATE_SPEC = GateSpec(
    quantifier="every", unit="ensemble",
    criteria=(Criterion("ratio_vs_members", "<=", CFG.max_ratio_vs_members),
              Criterion("ratio_vs_heuristic", "<", CFG.below_ratio_vs_heuristic),
              Criterion("sweep_rate", "<=", CFG.max_sweep_rate)),
    quantifier_phrase="for every ensemble:",
    min_units=3, baseline="the ensemble's own members, scored singly, and the longest-axis heuristic", baseline_nested=False,
    model_scored=True, min_seeds_full=3,
    notes="pooled nosp_pred_eval pred_cost over the held-out views outside the calibration fold, depth 2, SAH below; "
          "the voted tree shares its parents, so no member's tree is one of its choices; "
          "sweep_rate is swept / decided nodes on those views; thresholds proposed by the plan, awaiting owner confirmation")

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


def _score(ctx: Context, name: str, rows: Sequence[Sequence[float]], fingerprint: Optional[Tuple[str, str]]):
    """Fingerprinted tree CSV -> nosp_pred_eval. Returns ({view: its measured row}, provenance). The
    tool's own eta gate decides nothing here, so no --required-eta is passed. `fingerprint` is (path,
    sha256) of what chose the rows; None for an arm with no model, which then has no provenance."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    sha = po.sha256_file(Path(ctx.out["dataset"]))
    pred = ctx.stage_dir / f"{name}.csv"
    path, model_sha = fingerprint if fingerprint else ("none", "no-model")
    prov = po.write_predictions_csv(pred, "tree", rows, onnx=Path(path), model_sha256=model_sha, train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ctx.out["dataset"], "--hier", ctx.out["hier"], "--predictions", pred, "--out", prefix,
                   "--split-name", name], log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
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


def _session(ctx: Context, graph: str):
    """The deployed graph, refused unless it is tied to the dataset."""
    if po.train_dataset_sha(Path(graph)) != po.sha256_file(Path(ctx.out["dataset"])):
        raise fc.StepFailed(f"{graph} is not bound to {ctx.out['dataset']}")
    return H.StepSession(Path(graph))


def _ensemble_sessions(ctx: Context, name: str) -> List:
    return [_session(ctx, ctx.out["models"][str(seed)]) for seed in CFG.ensembles[name]]


def _fingerprint(ctx: Context, arm: str, name: str) -> Tuple[str, str]:
    """(path, sha256) of the graph, or the manifest of graphs, that made an arm's rows."""
    if arm == "member":
        graph = ctx.out["models"][name]
        return graph, po.sha256_file(Path(graph))
    manifest = ctx.out["manifests"][name]
    return manifest, po.sha256_file(Path(manifest))


def _require_onnxruntime() -> None:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed models "
                         "cannot be run (rule 9: no stand-in predictions)")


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


def train() -> Stage:
    """Plan Stage 2 Item 1: idea 09's recipe, unchanged, by its own script, once per seed. The dataset's
    fingerprint is stamped afterwards, because this flow refuses to score a model not tied to its
    dataset. The script fixes the split, so this stage is where the folds get their views."""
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
                    "--views-holdout", str(ctx.p["views_holdout"]), "--device", "cpu"], log=ctx.stage_dir / f"train_seed{seed}.log")
            run = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
            if run["hier_sha256"] != hier_sha:
                raise fc.StepFailed(f"seed {seed} did not train on {ctx.out['hier']}")
            if int(run["split_seed"]) != CFG.split_seed:
                raise fc.StepFailed(f"the trainer's split seed is {run['split_seed']}; configs/ensembles.json records {CFG.split_seed}")
            this_split = (run["train_view_indices"], run["holdout_view_indices"])
            if split is not None and this_split != split:
                raise fc.StepFailed(f"seed {seed} split the views differently from the seed before it")
            split = this_split
            metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
            ctx.metrics[f"holdout_axis_accuracy_seed{seed}"] = round(float(metrics["best_holdout_axis_accuracy"]), 5)
            graph = out_dir / "model.onnx"
            stamp_onnx(graph, provenance_for_dataset(ctx.out["dataset"]))
            models[str(seed)] = str(graph)
        manifests: Dict[str, str] = {}
        for name in ctx.p["ensembles"]:
            members = {str(seed): po.sha256_file(Path(models[str(seed)])) for seed in CFG.ensembles[name]}
            manifest = ctx.stage_dir / f"ensemble_{name}.json"
            manifest.write_text(json.dumps({"ensemble": name, "member_sha256": members}, indent=2), encoding="utf-8")
            manifests[name] = str(manifest)
        calibration, scored = V.split_heldout(split[1], CFG.calibration_every)
        return {"models": models, "manifests": manifests, "calibration_views": calibration, "scored_views": scored}
    return Stage("train", fn, "train_recursive_predictor.py per seed: idea 09's recipe, 3 disjoint ensembles of 3")


def calibrate() -> Stage:
    """Plan Stage 2 Item 3: each ensemble tries every threshold on the calibration fold, whose costs
    come from the tool that scores the arms. No scored view is read here."""
    def fn(ctx: Context):
        _require_onnxruntime()
        walk = H.tree_walker(_walk_exe(), Path(ctx.out["dataset"]), ctx.stage_dir / "walks")
        sweep = V.node_sweeper(S.require_binary(V.SWEEP_TOOL, "uncertainty-ensemble-vote"), Path(ctx.out["dataset"]),
                               ctx.stage_dir / "sweeps")
        views = ctx.out["calibration_views"]
        chosen: Dict[str, float] = {}
        table: Dict[str, Dict] = {}
        provenance = []
        for name in ctx.p["ensembles"]:
            members = _ensemble_sessions(ctx, name)
            trials = []
            for index, threshold in enumerate(CFG.thresholds):
                tag = f"{name}_threshold{index}"
                trees = V.build_trees(views, members, threshold, sweep, CFG.levels, walk, tag)
                got, prov = _score(ctx, tag, H.rows_of(V.splits_of(trees)), _fingerprint(ctx, "vote_sweep", name))
                _same_views(got, views, tag)
                provenance.append(prov)
                trials.append(V.Trial(threshold, sum(row["cost"] for row in got.values()), V.sweep_rate(trees)))
            trial, within = V.select_threshold(trials, CFG.max_sweep_rate)
            chosen[name] = trial.threshold
            table[name] = {"within_rate": within, "chosen": trial.threshold,
                           "trials": [{"threshold": t.threshold, "pooled_cost": t.pooled_cost, "sweep_rate": t.sweep_rate} for t in trials]}
            ctx.metrics[f"threshold_{name}"] = trial.threshold
        path = ctx.stage_dir / "calibration.json"
        path.write_text(json.dumps(table, indent=2), encoding="utf-8")
        return {"thresholds": chosen, "calibration": str(path), "prediction_provenance": provenance}
    return Stage("calibrate", fn, "each ensemble's disagreement threshold, on the calibration fold")


def rollouts() -> Stage:
    """Plan Stage 2 Items 2 and 4: every arm's trees on the scored views, autoregressively. The members
    run alone as idea 09 runs; the vote arms share one tree. Sweep rate and wall time are recorded."""
    def fn(ctx: Context):
        _require_onnxruntime()
        views = ctx.out["scored_views"]
        walk = H.tree_walker(_walk_exe(), Path(ctx.out["dataset"]), ctx.stage_dir / "walks")
        sweep = V.node_sweeper(S.require_binary(V.SWEEP_TOOL, "uncertainty-ensemble-vote"), Path(ctx.out["dataset"]),
                               ctx.stage_dir / "sweeps")
        trees: Dict[str, Dict] = {"heuristic": H.rows_of(H.rollout(views, H.heuristic_chooser, CFG.levels, walk, "heuristic")),
                                  "members": {}, "ensembles": {}}
        for seed in (str(s) for s in ctx.p["seeds"]):
            chooser = H.model_chooser(_session(ctx, ctx.out["models"][seed]))
            trees["members"][seed] = H.rows_of(H.rollout(views, chooser, CFG.levels, walk, f"seed{seed}"))
        for name in ctx.p["ensembles"]:
            members = _ensemble_sessions(ctx, name)
            vote = V.build_trees(views, members, None, None, CFG.levels, walk, f"{name}_vote")
            voted = V.build_trees(views, members, ctx.out["thresholds"][name], sweep, CFG.levels, walk, f"{name}_vote_sweep")
            trees["ensembles"][name] = {
                "vote": H.rows_of(V.splits_of(vote)),
                "vote_sweep": H.rows_of(V.splits_of(voted)),
                "swept": sum(tree.swept for tree in voted.values()),
                "decided": sum(tree.decided for tree in voted.values()),
                "sweep_rate": V.sweep_rate(voted),
                "disagreement_shares": V.share_at_or_above([d for tree in vote.values() for d in tree.disagreements], CFG.thresholds),
                # Per tree: one member's graph time (member by member) and all of them, one after the other.
                "single_us": [us for tree in voted.values() for us in tree.member_us],
                "all_members_us": [sum(tree.member_us) for tree in voted.values()],
                "sweep_node_us": [us for tree in voted.values() for us in tree.sweep_us],
                "tree_total_us": [sum(tree.member_us) + sum(tree.sweep_us) for tree in voted.values()],
            }
        path = ctx.stage_dir / "trees.json"
        path.write_text(json.dumps(trees), encoding="utf-8")
        return {"trees": str(path)}
    return Stage("rollouts", fn, "members, vote, vote plus sweep and the heuristic: depth-2 trees of every scored view")


def _arm_rows(trees: Mapping, ensembles: Sequence[str]) -> Dict[str, Tuple[str, str, List]]:
    """{arm's run name: (arm, member seed or ensemble, rows)}: every model arm of a rollout."""
    out = {f"seed{seed}": ("member", seed, rows) for seed, rows in trees["members"].items()}
    for name in ensembles:
        out[f"{name}_vote"] = ("vote", name, trees["ensembles"][name]["vote"])
        out[f"{name}_vote_sweep"] = ("vote_sweep", name, trees["ensembles"][name]["vote_sweep"])
    return out


def score_arms() -> Stage:
    """Plan Stage 2 Item 4 and Stage 3 Item 4: one tool, the same views and rays, Ct and Ci from the
    dataset. Every arm must have traced the same SAH tree on every view."""
    def fn(ctx: Context):
        trees = json.loads(Path(ctx.out["trees"]).read_text(encoding="utf-8"))
        views = ctx.out["scored_views"]
        heuristic, _ = _score(ctx, "heuristic", trees["heuristic"], None)
        _same_views(heuristic, views, "heuristic")
        scored: Dict[str, Dict] = {"heuristic": {str(v): row for v, row in heuristic.items()}}
        provenance = list(ctx.out["prediction_provenance"])
        for run_name, (arm, name, rows) in _arm_rows(trees, ctx.p["ensembles"]).items():
            got, prov = _score(ctx, run_name, rows, _fingerprint(ctx, arm, name))
            _same_views(got, views, run_name)
            provenance.append(prov)
            for view, row in got.items():
                if row["sah"] != heuristic[view]["sah"]:
                    raise fc.StepFailed(f"{run_name} view {view}: SAH {row['sah']} but {heuristic[view]['sah']} "
                                        "for the heuristic: the arms did not trace the same rays")
            scored[run_name] = {str(v): row for v, row in got.items()}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(scored), encoding="utf-8")
        return {"arms": str(path), "prediction_provenance": provenance}
    return Stage("score_arms", fn, "every arm: nosp_pred_eval tree mode on the same views and rays, trees built and traced whole")


def parity() -> Stage:
    """Plan Stage 3 Item 4: every arm's built trees against an all-triangles loop on a ray sample, by
    idea 38's tool (BruteForceIndex has no ray API), and each walked tree's leaves holding the root's
    triangles. A mismatch means the tree loses triangles, so nothing measured on it counts: ERROR."""
    def fn(ctx: Context):
        exe = _walk_exe()
        walk = H.tree_walker(exe, Path(ctx.out["dataset"]), ctx.stage_dir / "walks")
        trees = json.loads(Path(ctx.out["trees"]).read_text(encoding="utf-8"))
        arms = {"heuristic": trees["heuristic"]}
        arms.update({run_name: rows for run_name, (_, _, rows) in _arm_rows(trees, ctx.p["ensembles"]).items()})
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
            for view, records in walk(rows, ctx.out["scored_views"], name).items():
                if not H.leaves_cover_root(records):
                    raise fc.StepFailed(f"{name} view {view}: the leaves do not hold the root's triangles")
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
        trees = json.loads(Path(ctx.out["trees"]).read_text(encoding="utf-8"))
        calibration = json.loads(Path(ctx.out["calibration"]).read_text(encoding="utf-8"))
        heuristic = column(scored["heuristic"], "cost")
        sah = column(scored["heuristic"], "sah")
        ctx.metrics["heuristic_vs_sah"] = round(H.pooled_ratio(heuristic, sah), 5)

        def degenerate(run_name: str) -> int:
            return sum(row["degenerate"] > 0 for row in scored[run_name].values())

        rows, table, noise_table, latency_table, calibration_table, share_table, sah_notes, noise_notes = [], [], [], [], [], [], [], []
        for name in ctx.p["ensembles"]:
            member_costs = [column(scored[f"seed{seed}"], "cost") for seed in CFG.ensembles[name]]
            mean_members = V.mean_member_costs(member_costs)
            voted = column(scored[f"{name}_vote_sweep"], "cost")
            vote = column(scored[f"{name}_vote"], "cost")
            rollout = trees["ensembles"][name]
            vs_members, vs_heuristic = H.pooled_ratio(voted, mean_members), H.pooled_ratio(voted, heuristic)
            rows.append({"unit": f"ensemble {name}", "ratio_vs_members": vs_members, "ratio_vs_heuristic": vs_heuristic,
                         "sweep_rate": rollout["sweep_rate"]})
            voted_sah, vote_sah, members_sah = (H.pooled_ratio(c, sah) for c in (voted, vote, mean_members))
            vote_members = H.pooled_ratio(vote, mean_members)
            member_ratios = [H.pooled_ratio(one, mean_members) for one in member_costs]
            member_sah = [H.pooled_ratio(one, sah) for one in member_costs]
            spread = max(member_ratios) - min(member_ratios)
            ctx.metrics[f"ratio_vs_members_{name}"] = round(vs_members, 5)
            ctx.metrics[f"ratio_vs_heuristic_{name}"] = round(vs_heuristic, 5)
            ctx.metrics[f"sweep_rate_{name}"] = round(rollout["sweep_rate"], 5)
            ctx.metrics[f"vote_sweep_vs_sah_{name}"] = round(voted_sah, 5)
            ctx.metrics[f"vote_vs_sah_{name}"] = round(vote_sah, 5)
            ctx.metrics[f"mean_member_vs_sah_{name}"] = round(members_sah, 5)
            ctx.metrics[f"vote_vs_members_{name}"] = round(vote_members, 5)
            ctx.metrics[f"member_spread_{name}"] = round(spread, 5)
            table.append(f"| {name} | {ctx.out['thresholds'][name]:g} | {vs_members:.5f} | {vs_heuristic:.5f} | {rollout['sweep_rate']:.4f} | "
                         f"{voted_sah:.5f} | {vote_members:.5f} | {vote_sah:.5f} | {members_sah:.5f} | {min(member_sah):.5f}-{max(member_sah):.5f} | "
                         f"{degenerate(f'{name}_vote_sweep')} / {degenerate(f'{name}_vote')} |")
            noise_table.append(f"| {name} | {' / '.join(f'{r:.5f}' for r in member_ratios)} | {spread:.5f} | {1.0 - vs_members:+.5f} | {1.0 - vote_members:+.5f} |")
            single, members_all, node, total = (V.percentiles_us(rollout[key]) for key in ("single_us", "all_members_us", "sweep_node_us", "tree_total_us"))
            ctx.metrics[f"single_member_tree_us_p99_{name}"] = round(single[1], 1)
            ctx.metrics[f"all_members_tree_us_p99_{name}"] = round(members_all[1], 1)
            ctx.metrics[f"sweep_node_us_p99_{name}"] = round(node[1], 1)
            ctx.metrics[f"tree_total_us_p99_{name}"] = round(total[1], 1)
            latency_table.append(f"| {name} | {single[0]:.0f} / {single[1]:.0f} | {members_all[0]:.0f} / {members_all[1]:.0f} | "
                                 f"{node[0]:.0f} / {node[1]:.0f} | {total[0]:.0f} / {total[1]:.0f} |")
            for trial in calibration[name]["trials"]:
                picked = " (chosen)" if trial["threshold"] == calibration[name]["chosen"] else ""
                calibration_table.append(f"| {name} | {trial['threshold']:g}{picked} | {trial['pooled_cost']:.1f} | {trial['sweep_rate']:.4f} |")
            if not calibration[name]["within_rate"]:
                calibration_table.append(f"| {name} | no threshold was within the rate on this fold, so the highest stands | | |")
            share_table.append(f"| {name} | " + " | ".join(f"{share:.4f}" for share in rollout["disagreement_shares"].values()) + " |")
            sah_notes.append(f"{name} {voted_sah:.4f}")
            noise_notes.append(f"{name} {spread:.4f}")
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["ensembles"]))
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"ensembles: { {n: list(CFG.ensembles[n]) for n in ctx.p['ensembles']} }  ",
                 f"scored views: {len(ctx.out['scored_views'])}, calibration views: {len(ctx.out['calibration_views'])}, "
                 f"predicted levels: {CFG.levels}  ", f"gate: {GATE}  ", f"{PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} ensembles pass**", "",
                 "| ensemble | threshold | vote+sweep / mean member (GATE) | vote+sweep / heuristic (GATE) | sweep rate (GATE) | vote+sweep / SAH | "
                 "vote / mean member | vote / SAH | mean member / SAH | member / SAH, min-max | degenerate views (vote+sweep / vote) |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|", *table, "",
                 f"Heuristic / SAH: {ctx.metrics['heuristic_vs_sah']:.5f}. **The gate does not compare against SAH**, so a PASS with "
                 "vote+sweep / SAH above 1.0 means the ensemble beat its members and the heuristic and still cost more than a plain SAH tree. "
                 "All costs here are nosp_pred_eval's: the predicted levels, then SAH below them. Idea 09's own ratios come from "
                 "nosp_recursive_eval, which stops at the predicted levels, so they do not compare with these.", "",
                 "## Training noise", "",
                 "| ensemble | each member / mean member | member spread (max - min) | vote+sweep gain on the mean member | vote gain on the mean member |",
                 "|---|---|---:|---:|---:|", *noise_table, "",
                 "The members differ only in their seed. A gain smaller than the spread cannot be told apart from training noise in one "
                 "ensemble, even where it clears the gate.", "",
                 "## The threshold, on the calibration fold", "",
                 "| ensemble | threshold | pooled cost | sweep rate |", "|---|---|---:|---:|", *calibration_table, "",
                 "The cheapest within the gate's sweep rate, a tie to the higher threshold. These views are held out from training and do "
                 "not reach the gate. They are a small fold, so the choice is itself noisy.", "",
                 "## How often the members disagree, on the scored views", "",
                 "Share of the vote-only arm's decided nodes at or above each threshold:", "",
                 "| ensemble | " + " | ".join(f"{t:g}" for t in CFG.thresholds) + " |", "|---|" + "---:|" * len(CFG.thresholds), *share_table, "",
                 "## Latency (reported, not gated)", "",
                 "| ensemble | one member's graph per tree, p50 / p99 (us) | all members per tree, one after the other | one swept node | "
                 "members and sweeps per tree |", "|---|---:|---:|---:|---:|", *latency_table, "",
                 "Wall time on this machine, whatever else it was doing: Python and ONNX Runtime for the graphs, the labeler inside "
                 "uev_node_sweep for a swept node, threads sharing cores. The walk is not included, and neither number compares with the "
                 "C++ engine's inference p99. A degenerate view has a refused split, or none: SAH from that node down.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        note = (f"vote+sweep / SAH (reported, not gated): {', '.join(sah_notes)}; member spread in training noise: {', '.join(noise_notes)}, "
                f"a smaller gain cannot be told apart from it; {PROVISIONAL}")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and the pinned file are parameters so that editing either re-runs the flow.
        common=dict(shells=None, datagen_seed=1337, ensembles=list(CFG.ensembles), seeds=CFG.seeds_of(list(CFG.ensembles)),
                    config=json.loads(V.CONFIG.read_text(encoding="utf-8")), pinned_sha256=pinned_sha256()),
        # Views, rays, epochs and held-out views are the control's (idea 09).
        full=dict(views=240, rays=64, epochs=60, views_holdout=60, parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, ensembles=["E1", "E2"], seeds=CFG.seeds_of(["E1", "E2"]), epochs=4, views_holdout=6,
                   parity_views=2, parity_samples=64),
    ),
    stages=[S.datagen(), labels(), train(), calibrate(), rollouts(), score_arms(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
