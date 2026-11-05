"""
Idea 50 - leave one mesh out protocol, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_leave_one_mesh_out_protocol.md

The reusable part is scripts/lomo_protocol.py. This flow is its first use, on idea 09's recipe unchanged:
for each of the five meshes and each seed, train on the other four and score on the one left out.

    datasets     nosp_datagen per mesh, one orbit, shared cache (for nosp_pred_eval and the walks)
    labels       nosp_hier_datagen per mesh: idea 09's label trees
    train        the recipe per fold and seed, on the four training meshes' training views
    eval         nosp_recursive_eval on the held-out mesh: the model and that mesh's heuristic (the gate)
    vs_sah       the same models' trees through nosp_pred_eval: model and SAH below it against plain SAH
    parity       the built trees against an all-triangles loop on a ray sample
    summary      the ONE deciding stage

Every number is measured (rule 9). The gate compares against the longest-axis heuristic only, so passing it
does not mean beating SAH; the SAH ratio is in the report and the verdict's detail and decides nothing.

The gate is PROVISIONAL: its threshold is the plan's proposal and awaits owner confirmation. Nothing here
binds any other idea: making this protocol a rule is an owner decision.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, Mapping, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: those folders hold a run_flow.py too, and this idea's own must win.
for _other in ("47_hybrid_global_local_split", "48_failure_mining_curriculum"):
    _folder = _playground / _other / "scripts"
    if str(_folder) not in sys.path:
        sys.path.append(str(_folder))

import flow_common as fc  # type: ignore # noqa: E402
import lomo_protocol as P  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_hybrid as H  # type: ignore # noqa: E402  (idea 47: the walk, the rollout and the rows, called unchanged)
from eval_recursive_predictor import parse_view_records  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from nosp_hier_schema import load_hier_dataset  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

try:
    import train_weighted as T  # type: ignore # noqa: E402  (idea 48: the recipe with view weights, called at 1.0)
except ImportError:  # no torch: the flow's train stage turns this into Incomplete
    T = None

CFG = P.load_config()
FOLDS = P.folds(P.mesh_names(CFG.meshes))

GATE = ("for every held-out mesh x seed: pooled depth-2 model cost / pooled depth-2 heuristic cost "
        "on the held-out mesh < 1.0")

GATE_SPEC = GateSpec(
    quantifier="every", unit="held-out mesh x seed",
    criteria=(Criterion(P.RATIO_METRIC, "<", CFG.max_ratio_vs_heuristic),),
    quantifier_phrase="for every held-out mesh x seed:",
    min_units=15, baseline="the longest-axis heuristic (t = 0.5) on the same held-out mesh", baseline_nested=False,
    model_scored=True, min_seeds_full=3,
    notes="pooled nosp_recursive_eval cost over every view of the held-out mesh; "
          "threshold proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's threshold awaits owner confirmation, and this protocol binds no other idea"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
ROTATION_TOLERANCE = 1e-4

# The flow hash covers only this idea's scripts/ and _shared/*.py, and import_scan does not follow imports
# through another idea's folder. The first two reach the flow that way. The third is the script
# train_weighted.py restates and split_views mirrors. Params carries the three hashes, so a change re-runs the flow.
PINNED = ("playground/47_hybrid_global_local_split/scripts/train_hybrid.py",
          "playground/48_failure_mining_curriculum/scripts/train_weighted.py",
          "tools/training/train_recursive_predictor.py")


def pinned_sha256() -> Dict[str, str]:
    root = _playground.parent
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in PINNED}


# -- helpers --------------------------------------------------------------------------

def _walk_exe() -> Path:
    return S.require_binary(H.TREE_TOOL, "recursive-node-wise-with-view-selection")


def _require_training() -> None:
    try:
        import onnx  # noqa: F401
        import onnxruntime  # noqa: F401
        import torch  # noqa: F401
    except ImportError as exc:
        raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train or run")
    if T is None:
        raise Incomplete("idea 48's train_weighted.py could not be imported in the flow interpreter; nothing to train")


def _all_views(ctx: Context) -> list:
    return list(range(int(ctx.p["views"])))


def _same_views(got: Mapping[int, object], views: Sequence[int], name: str) -> None:
    if set(got) != {int(v) for v in views}:
        raise fc.StepFailed(f"{name} was not scored on exactly its views: {sorted(set(got) ^ {int(v) for v in views})[:8]}")


def _rotations(hier: Path) -> np.ndarray:
    _, views, _ = load_hier_dataset(hier)
    pose = views["pose"]
    return np.stack([pose["rotW"], pose["rotX"], pose["rotY"], pose["rotZ"]], axis=1).astype(np.float64)


def column(costs: Mapping[str, Mapping[str, float]], key: str) -> Dict[int, float]:
    return {int(v): float(row[key]) for v, row in costs.items()}


# -- stages -----------------------------------------------------------------------------

def datasets() -> Stage:
    """Plan Stage 3 Item 4, on each dataset's own record: one mesh, the same views and rays, Ct and Ci.
    The gate's costs do not come from these. nosp_pred_eval and the walks read them."""
    def fn(ctx: Context):
        if ctx.dataset_override is not None:
            raise fc.StepFailed("--dataset names one dataset; this flow measures five meshes and collects its own")
        meshes = {name: str(path) for name, path in P.checked_mesh_paths(CFG.meshes, _playground.parent).items()}
        paths: Dict[str, str] = {}
        for mesh in CFG.meshes:
            log_dir = ctx.stage_dir / mesh.name
            log_dir.mkdir(parents=True, exist_ok=True)
            tag = f"{mesh.name}_v{ctx.p['views']}_r{ctx.p['rays']}_seed{ctx.p['datagen_seed']}_fixed"
            ds = fc.ensure_dataset(S.CACHE / f"{tag}.nospds", views=ctx.p["views"], radius_scales=None, rays=ctx.p["rays"],
                                   seed=ctx.p["datagen_seed"], log_dir=log_dir, extra_args=["--mesh", meshes[mesh.name]])
            prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
            if prov["mesh_sha256"] != mesh.sha256:
                raise fc.StepFailed(f"{ds.name} was collected from mesh {prov['mesh_sha256']}, not {mesh.name}'s {mesh.sha256}")
            if int(prov["record_count"]) != int(ctx.p["views"]) or int(prov["ray_grid"]) != int(ctx.p["rays"]):
                raise fc.StepFailed(f"{ds.name}: {prov['record_count']} views, {prov['ray_grid']} rays; "
                                    f"this run uses {ctx.p['views']} and {ctx.p['rays']}")
            if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
                raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                                    f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
            paths[mesh.name] = str(ds)
        return {"mesh_paths": meshes, "datasets": paths}
    return Stage("datasets", fn, "nosp_datagen per mesh, one orbit (shared cache); mesh, views, rays and Ct, Ci checked")


def labels() -> Stage:
    """Plan Stage 2 Item 1: idea 09's label trees for each mesh, on the poses of its dataset. A view index
    must be the same camera direction on every mesh, or the report's never-seen-direction row would be false."""
    def fn(ctx: Context):
        trees: Dict[str, str] = {}
        first = None
        for mesh in CFG.meshes:
            out = ctx.stage_dir / mesh.name / "trees.hier"
            out.parent.mkdir(parents=True, exist_ok=True)
            fc.run([S.require_binary(H.AXIS_LABELS, "recursive-node-wise-predictor"), "--mesh", ctx.out["mesh_paths"][mesh.name],
                    "--out", out, "--views", str(ctx.p["views"]), "--rays", str(ctx.p["rays"]), "--seed", str(ctx.p["datagen_seed"]),
                    "--max-depth", str(CFG.label_depth), "--dataset", ctx.out["datasets"][mesh.name]],
                   log=out.parent / "hier_datagen.log")
            header, _, nodes = load_hier_dataset(out)
            if abs(header.ct - EXPECTED_CT) > 1e-6 or abs(header.ci - EXPECTED_CI) > 1e-6:
                raise fc.StepFailed(f"{out}: Ct {header.ct}, Ci {header.ci}; every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
            if int(header.view_count) != int(ctx.p["views"]):
                raise fc.StepFailed(f"{out}: {header.view_count} views; this run uses {ctx.p['views']}")
            rotations = _rotations(out)
            first = rotations if first is None else first
            if np.abs(rotations - first).max() > ROTATION_TOLERANCE:
                raise fc.StepFailed(f"{mesh.name}: a view index is not the same camera direction as on {CFG.meshes[0].name}")
            ctx.metrics[f"label_nodes_{mesh.name}"] = float(len(nodes))
            trees[mesh.name] = str(out)
        return {"hier": trees}
    return Stage("labels", fn, "nosp_hier_datagen per mesh: idea 09's label trees, on the dataset's poses")


def train_folds() -> Stage:
    """Plan Stage 2 Item 2: idea 09's recipe per fold and seed, on the four training meshes' training
    views, by idea 48's trainer at weight 1.0 for every view. That trainer takes any set of views, and at
    weight 1.0 test_curriculum_tools.py checks it against train_recursive_predictor.py to the byte. The
    recipe's script reads only one .hier, so it cannot be run on four. Each model starts from its seed's
    weights, and each fold keeps idea 09's view split on every mesh, so the training views per mesh and the
    epochs are the recipe's. The held-out mesh's batches are read after training, for the accuracy line only."""
    def fn(ctx: Context):
        _require_training()
        hier, meshes = ctx.out["hier"], ctx.out["mesh_paths"]
        train_views, heldout_views = P.split_views(ctx.p["views"], ctx.p["views_holdout"], CFG.split_seed)
        by_mesh = {name: T.load_batches(Path(hier[name]), Path(meshes[name]), _all_views(ctx)) for name in hier}
        entries = {name: P.manifest_entry(name, Path(meshes[name]), Path(hier[name])) for name in hier}
        models: Dict[str, Dict[str, str]] = {}
        manifests: Dict[str, str] = {}
        for fold in FOLDS:
            manifest = P.fold_manifest(fold, entries)
            P.assert_no_mesh_leak(fold, manifest)
            path = ctx.stage_dir / fold.held_out / "manifest.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({**manifest, "train_views": train_views, "heldout_views": heldout_views}, indent=1), encoding="utf-8")
            manifests[fold.held_out] = po.sha256_file(path)
            pool = P.pool_by_mesh(fold, {name: {v: by_mesh[name][v] for v in train_views} for name in fold.train})
            unseen_direction = P.pool_by_mesh(fold, {name: {v: by_mesh[name][v] for v in heldout_views} for name in fold.train})
            models[fold.held_out] = {}
            for seed in (int(s) for s in ctx.p["seeds"]):
                graph = ctx.stage_dir / fold.held_out / f"seed{seed}" / "model.onnx"
                model, info = T.train(pool, {key: 1.0 for key in pool}, seed=seed, epochs=ctx.p["epochs"], out_path=graph)
                tag = f"{fold.held_out}_seed{seed}"
                ctx.metrics[f"axis_accuracy_held_out_mesh_{tag}"] = round(T.heldout_axis_accuracy(model, by_mesh[fold.held_out]), 5)
                ctx.metrics[f"axis_accuracy_training_meshes_heldout_views_{tag}"] = round(T.heldout_axis_accuracy(model, unseen_direction), 5)
                print(f"held out {fold.held_out} seed {seed}: {info['views']} views, "
                      f"loss {info['first_loss']:.4f} -> {info['final_loss']:.4f}", flush=True)
                models[fold.held_out][str(seed)] = str(graph)
        return {"models": models, "manifest_sha256": manifests, "train_views": train_views, "heldout_views": heldout_views}
    return Stage("train", fn, "the recipe per fold and seed, on the other four meshes' training views")


def eval_folds() -> Stage:
    """Plan Stage 2 Item 3: each model on its held-out mesh, every view, by nosp_recursive_eval, which also
    traces that mesh's heuristic and label tree on the same rays with the .hier's Ct and Ci."""
    def fn(ctx: Context):
        exe = S.require_binary("nosp_recursive_eval.exe", "recursive-node-wise-predictor")
        costs: Dict[str, Dict] = {}
        provenance = []
        path = ctx.stage_dir / "costs.json"
        for fold in FOLDS:
            name = fold.held_out
            costs[name] = {}
            for seed, graph in ctx.out["models"][name].items():
                proc = fc.run([exe, "--hier", ctx.out["hier"][name], "--mesh", ctx.out["mesh_paths"][name], "--onnx", graph,
                               "--levels", str(CFG.levels), "--baseline-levels", str(CFG.baseline_levels),
                               "--rays", str(ctx.p["rays"]), "--latency-repeats", "1"],
                              log=ctx.stage_dir / f"{name}_seed{seed}.log")
                records = {int(r["view"]): r for r in parse_view_records(proc.stdout)}
                _same_views(records, _all_views(ctx), f"{name} seed {seed}")
                costs[name][seed] = {str(v): {"model": float(r["cost_depth2"]), "heuristic": float(r["cost_heuristic"]),
                                              "labels": float(r["cost_label"])} for v, r in records.items()}
                provenance.append({"csv": str(path), "onnx": graph, "mode": "tree", "rows": len(records),
                                   "model_sha256": po.sha256_file(Path(graph)),
                                   "train_dataset_sha256": ctx.out["manifest_sha256"][name],
                                   "eval_dataset_sha256": po.sha256_file(Path(ctx.out["hier"][name]))})
        path.write_text(json.dumps(costs), encoding="utf-8")
        return {"costs": str(path), "gate_provenance": provenance}
    return Stage("eval", fn, "nosp_recursive_eval: model and heuristic on the held-out mesh, every view")


def vs_sah() -> Stage:
    """Reported, not gated. The models' trees on their held-out meshes, autoregressively, by the deployed
    graph, then nosp_pred_eval: those levels with SAH below them, against plain SAH on the same rays.
    nosp_pred_eval binds a model to the dataset it scores, and a held-out mesh is by design not what the
    model trained on, so its CSV states the true fingerprints and it runs as --allow-unbound-forensics
    (exit 6, report written): the tool's own word for a run that is not a gate result. This is not one."""
    def fn(ctx: Context):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                             "cannot be run (rule 9: no stand-in predictions)")
        exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
        views_all = _all_views(ctx)
        scored: Dict[str, Dict] = {}
        trees: Dict[str, Dict] = {}
        provenance = list(ctx.out["gate_provenance"])
        for fold in FOLDS:
            name = fold.held_out
            dataset = Path(ctx.out["datasets"][name])
            walk = H.tree_walker(_walk_exe(), dataset, ctx.stage_dir / "walks")
            scored[name], trees[name] = {}, {}
            for seed, graph in ctx.out["models"][name].items():
                tag = f"{name}_seed{seed}"
                rows = H.rows_of(H.rollout(views_all, H.model_chooser(H.StepSession(Path(graph))), CFG.levels, walk, tag))
                trees[name][seed] = rows
                pred = ctx.stage_dir / f"{tag}.csv"
                prov = po.write_predictions_csv(pred, "tree", rows, onnx=Path(graph), model_sha256=po.sha256_file(Path(graph)),
                                                train_sha256=ctx.out["manifest_sha256"][name], eval_sha256=po.sha256_file(dataset))
                prefix = ctx.stage_dir / tag
                proc = fc.run([exe, "--labels", dataset, "--hier", ctx.out["hier"][name], "--predictions", pred, "--out", prefix,
                               "--split-name", tag, "--allow-unbound-forensics"], log=ctx.stage_dir / f"{tag}.log", ok_codes=(3, 6))
                if proc.returncode == 3:
                    tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
                    raise Incomplete(f"nosp_pred_eval could not score {tag}: {tail}")
                with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
                    views = {int(r["view_id"]): {"cost": float(r["pred_cost"]), "sah": float(r["sah_cost_rebuilt"]),
                                                 "degenerate": int(r["degenerate"])} for r in csv.DictReader(f)}
                _same_views(views, views_all, tag)
                scored[name][seed] = {str(v): row for v, row in views.items()}
                provenance.append(prov.__dict__)
        scored_path, trees_path = ctx.stage_dir / "vs_sah.json", ctx.stage_dir / "trees.json"
        scored_path.write_text(json.dumps(scored), encoding="utf-8")
        trees_path.write_text(json.dumps(trees), encoding="utf-8")
        return {"vs_sah": str(scored_path), "trees": str(trees_path), "prediction_provenance": provenance}
    return Stage("vs_sah", fn, "nosp_pred_eval tree mode on the held-out mesh: model and SAH below it against plain SAH (reported only)")


def parity() -> Stage:
    """Plan Stage 3 Item 4: every model's built trees against an all-triangles loop on a ray sample, by
    idea 38's tool (BruteForceIndex has no ray API), and each walked tree's leaves holding the root's
    triangles. A mismatch: ERROR."""
    def fn(ctx: Context):
        exe = _walk_exe()
        trees = json.loads(Path(ctx.out["trees"]).read_text(encoding="utf-8"))
        rays = hits = mismatches = 0
        for fold in FOLDS:
            name = fold.held_out
            dataset = ctx.out["datasets"][name]
            walk = H.tree_walker(exe, Path(dataset), ctx.stage_dir / "walks")
            for seed in ctx.out["models"][name]:
                tag = f"{name}_seed{seed}"
                csv_path = ctx.stage_dir / f"{tag}.csv"
                H.write_rows(csv_path, trees[name][seed])
                proc = fc.run([exe, "parity", "--dataset", dataset, "--rows", csv_path, "--max-views", str(ctx.p["parity_views"]),
                               "--samples", str(ctx.p["parity_samples"])], log=ctx.stage_dir / f"{tag}.log")
                fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
                rays += int(fields["rays"])
                hits += int(fields["hits"])
                mismatches += int(fields["mismatches"])
                for view, records in walk(trees[name][seed], _all_views(ctx), tag).items():
                    if not H.leaves_cover_root(records):
                        raise fc.StepFailed(f"{tag} view {view}: the leaves do not hold the root's triangles")
        if not hits:
            raise fc.StepFailed("the parity sample hit no triangle, so it checked nothing")
        ctx.metrics["parity_rays"] = float(rays)
        ctx.metrics["parity_hits"] = float(hits)
        ctx.metrics["parity_mismatches"] = float(mismatches)  # any mismatch has already ended the flow
        return {}
    return Stage("parity", fn, "every model's built trees vs an all-triangles loop on a ray sample; triangles conserved")


def summary() -> Stage:
    def fn(ctx: Context):
        costs = json.loads(Path(ctx.out["costs"]).read_text(encoding="utf-8"))
        sah_runs = json.loads(Path(ctx.out["vs_sah"]).read_text(encoding="utf-8"))
        heldout_views = ctx.out["heldout_views"]
        rows, table, sah_table, sah_notes = [], [], [], []
        for fold in FOLDS:
            name = fold.held_out
            for seed in (str(s) for s in ctx.p["seeds"]):
                run = costs[name][seed]
                model, heuristic, tree = column(run, "model"), column(run, "heuristic"), column(run, "labels")
                one = P.row(fold, int(seed), P.pooled(model), P.pooled(heuristic))
                rows.append(one)
                ratio = one[P.RATIO_METRIC]
                unseen = P.pooled(model, heldout_views) / P.pooled(heuristic, heldout_views)
                vs_labels = P.pooled(model) / P.pooled(tree)
                better = sum(model[v] < heuristic[v] for v in model)
                arm = sah_runs[name][seed]
                arm_cost, sah = column(arm, "cost"), column(arm, "sah")
                vs_plain_sah = P.pooled(arm_cost) / P.pooled(sah)
                degenerate = sum(int(r["degenerate"]) > 0 for r in arm.values())
                tag = f"{name}_seed{seed}"
                ctx.metrics[f"ratio_vs_heuristic_{tag}"] = round(ratio, 5)
                ctx.metrics[f"ratio_vs_heuristic_never_seen_direction_{tag}"] = round(unseen, 5)
                ctx.metrics[f"ratio_vs_label_tree_{tag}"] = round(vs_labels, 5)
                ctx.metrics[f"model_vs_sah_{tag}"] = round(vs_plain_sah, 5)
                ctx.metrics[f"views_improved_{tag}"] = float(better)
                table.append(f"| {name} | {seed} | {ratio:.5f} | {unseen:.5f} | {vs_labels:.5f} | {better} / {len(model)} | "
                             f"{ctx.metrics[f'axis_accuracy_held_out_mesh_{tag}']:.4f} | "
                             f"{ctx.metrics[f'axis_accuracy_training_meshes_heldout_views_{tag}']:.4f} |")
                sah_table.append(f"| {name} | {seed} | {vs_plain_sah:.5f} | {degenerate} / {len(arm)} |")
                sah_notes.append(f"{name} x seed {seed} {vs_plain_sah:.4f}")
        result = GATE_SPEC.evaluate(rows, expected=len(FOLDS) * len(ctx.p["seeds"]))
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"meshes: {P.mesh_names(CFG.meshes)}  ", f"seeds: {ctx.p['seeds']}  ",
                 f"views per mesh: {ctx.p['views']}, rays: {ctx.p['rays']}, predicted levels: {CFG.levels}, epochs: {ctx.p['epochs']}  ",
                 f"training views per training mesh: {len(ctx.out['train_views'])}; never trained on any mesh: {len(heldout_views)}  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} held-out mesh x seed units pass**", "",
                 "| held-out mesh | seed | model / heuristic (GATE) | same, never-seen directions only | model / label tree | "
                 "views improved | axis accuracy, held-out mesh | axis accuracy, training meshes' held-out views |",
                 "|:---|---:|---:|---:|---:|---:|---:|---:|", *table, "",
                 "The gate pools every view of the held-out mesh. A view index is the same camera direction on every mesh, "
                 "so the views the recipe's split keeps out of training were never seen in any mesh; that column is the "
                 "stricter reading, and it decides nothing. Axis accuracy compares with the labeler's own axis.", "",
                 "## Against SAH (reported, not gated)", "",
                 "| held-out mesh | seed | model / SAH | degenerate views |",
                 "|:---|---:|---:|---:|", *sah_table, "",
                 "**The gate does not compare against SAH**, so a PASS with model / SAH above 1.0 means the model beat the "
                 "longest-axis heuristic and still cost more than a plain SAH tree. These costs are nosp_pred_eval's: the "
                 "predicted levels, then SAH below them. The gate's costs are nosp_recursive_eval's, which stops at the predicted "
                 "levels, so the two columns do not compare with each other. nosp_pred_eval ran as a forensic run, because a "
                 "held-out mesh is by design not what the model trained on. A degenerate view has a refused split, or none: "
                 "SAH from that node down.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        note = f"model / SAH (reported, not gated): {'; '.join(sah_notes)}; {PROVISIONAL}"
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and the pinned files are parameters so that editing either re-runs the flow.
        common=dict(datagen_seed=1337, seeds=[1337, 7, 42], config=json.loads(P.CONFIG.read_text(encoding="utf-8")),
                    pinned_sha256=pinned_sha256()),
        # Views, rays, epochs and held-out views are the control's (idea 09), per mesh.
        full=dict(views=240, rays=64, epochs=60, views_holdout=60, parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=4, views_holdout=6, parity_views=2, parity_samples=64),
    ),
    stages=[datasets(), labels(), train_folds(), eval_folds(), vs_sah(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
