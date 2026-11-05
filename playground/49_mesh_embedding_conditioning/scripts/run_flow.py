"""
Idea 49 - mesh embedding conditioning, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_mesh_embedding_conditioning.md

Does a hand-built mesh descriptor help idea 09's node model on a mesh it never saw? Under idea 50's
protocol, for each of the five meshes and each seed, two arms train on the other four and are scored on the
one left out: the recipe unchanged (idea 50's arm, retrained here) and the same model with the descriptor.

    datasets     nosp_datagen per mesh, one orbit, shared cache (for nosp_pred_eval and the walks)
    labels       nosp_hier_datagen per mesh: idea 09's label trees
    descriptors  the eight descriptors per mesh, normalized per fold on its training meshes only
    train        both arms per fold and seed, on the four training meshes' training views
    eval         nosp_recursive_eval on the held-out mesh: both arms and that mesh's heuristic (the gate)
    vs_sah       the same models' trees through nosp_pred_eval: each arm and SAH below it against plain SAH
    parity       the built trees against an all-triangles loop on a ray sample
    summary      the ONE deciding stage

Every number is measured (rule 9). The two scorers do not compare with each other, so the report names the
scorer of every column. The gate does not compare against SAH, so passing it does not mean beating SAH; the
SAH ratios and the seed-to-seed spread are reported and decide nothing.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Sequence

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
for _other in ("47_hybrid_global_local_split", "48_failure_mining_curriculum", "50_leave_one_mesh_out_protocol"):
    _folder = _playground / _other / "scripts"
    if str(_folder) not in sys.path:
        sys.path.append(str(_folder))

import flow_common as fc  # type: ignore # noqa: E402
import lomo_protocol as P  # type: ignore # noqa: E402  (idea 50: folds, leak proof, split, pooling)
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_hybrid as H  # type: ignore # noqa: E402  (idea 47: the walk, the rollout and the rows, called unchanged)
from eval_recursive_predictor import parse_view_records  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from nosp_hier_schema import load_hier_dataset  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

try:
    import train_conditioned as TC  # noqa: E402
    import train_weighted as T  # type: ignore # noqa: E402  (idea 48: the recipe, called at weight 1.0: the no-descriptor arm)
except ImportError:  # no torch: the flow's descriptors stage turns this into Incomplete
    T = TC = None

CFG = P.load_config()
FOLDS = P.folds(P.mesh_names(CFG.meshes))
DESCRIPTORS_CONFIG = IDEA / "configs" / "descriptors.json"
_RAW = json.loads(DESCRIPTORS_CONFIG.read_text(encoding="utf-8"))

ARMS = ("no_descriptor", "conditioned")
RATIO_NO_DESCRIPTOR = "ratio_vs_no_descriptor"

GATE = ("for every held-out mesh: pooled conditioned-model cost / pooled depth-2 heuristic cost < 1.0, "
        "and pooled over all folds conditioned-model cost / no-descriptor cost <= 0.99")

GATE_SPEC = GateSpec(
    quantifier="every", unit="held-out mesh",
    criteria=(Criterion(P.RATIO_METRIC, "<", float(_RAW["gate"]["max_ratio_vs_heuristic"])),
              Criterion(RATIO_NO_DESCRIPTOR, "<=", float(_RAW["gate"]["max_ratio_vs_no_descriptor"]))),
    quantifier_phrase="for every held-out mesh:",
    min_units=5, baseline="the same recursive model with no descriptor, on the same folds", baseline_nested=False,
    model_scored=True, min_seeds_full=3,
    notes="pooled nosp_recursive_eval cost over every view and seed of the held-out mesh; ratio_vs_no_descriptor "
          "is one number over all folds, the same on every row; thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
ROTATION_TOLERANCE = 1e-4
SAME_COST_TOLERANCE = 1e-5  # relative: both arms' reference costs come from one tool on the same rays

# The flow hash covers only this idea's scripts/ and _shared/*.py, and import_scan does not follow imports
# through another idea's folder or the repository's scripts/. Plan Stage 1 Item 4 pins the protocol; the
# others reach the flow the same way, and the last is the script train_weighted.py restates and
# lomo_protocol's split mirrors. Params carries the hashes, so a change re-runs the flow.
PINNED = ("playground/50_leave_one_mesh_out_protocol/scripts/lomo_protocol.py",
          "playground/47_hybrid_global_local_split/scripts/train_hybrid.py",
          "playground/48_failure_mining_curriculum/scripts/train_weighted.py",
          "scripts/geometry_descriptors.py",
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
    if T is None or TC is None:
        raise Incomplete("the trainers could not be imported in the flow interpreter; nothing to train")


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


def check_same_reference(runs: Mapping[str, Mapping[str, Mapping[str, float]]], key: str, name: str) -> None:
    """Plan Stage 3 Item 4: a reference cost that no model chose must not change between arms and seeds,
    or the runs were not scored on the same views and rays. {run: {view: {key: cost}}}."""
    first = None
    for run, costs in runs.items():
        got = column(costs, key)
        first = got if first is None else first
        if set(got) != set(first):
            raise fc.StepFailed(f"{name} {run}: scored on other views than the first run")
        for view, value in got.items():
            if abs(value - first[view]) > SAME_COST_TOLERANCE * max(abs(first[view]), 1.0):
                raise fc.StepFailed(f"{name} {run} view {view}: {key} {value} against {first[view]} in the first run")


# -- the numbers the gate and the report read: pure, so they are tested -----------------

def total(runs: Mapping[str, Mapping[str, Mapping[str, float]]], seeds: Sequence[str], key: str) -> float:
    """Sum over `seeds` of the pooled cost over every view. {seed: {view: {key: cost}}}."""
    return float(sum(P.pooled(column(runs[str(seed)], key)) for seed in seeds))


def gate_rows(costs: Mapping, meshes: Sequence[str], seeds: Sequence[str]) -> List[dict]:
    """One row per held-out mesh. The plan's unit is the mesh (min 5), so a mesh's ratio pools its views
    and seeds. RATIO_NO_DESCRIPTOR pools over all folds, as the gate sentence says, so it is one number and
    every row carries it. Scorer: nosp_recursive_eval for all of them. Costs: {arm: {mesh: {seed: {view: row}}}}."""
    arm = {name: {mesh: total(costs[name][mesh], seeds, "model") for mesh in meshes} for name in ARMS}
    all_folds = sum(arm["conditioned"].values()) / sum(arm["no_descriptor"].values())
    rows = []
    for mesh in meshes:
        heuristic = total(costs["conditioned"][mesh], seeds, "heuristic")
        rows.append({"unit": mesh, "mesh": mesh, "cost": arm["conditioned"][mesh], "baseline": heuristic,
                     P.RATIO_METRIC: arm["conditioned"][mesh] / heuristic, RATIO_NO_DESCRIPTOR: all_folds,
                     "ratio_vs_no_descriptor_this_mesh": arm["conditioned"][mesh] / arm["no_descriptor"][mesh]})
    return rows


def seed_spread(costs: Mapping, meshes: Sequence[str], seeds: Sequence[str]) -> dict:
    """The noise to read a gain against, measured on this run's own arms. Reported, decides nothing.

    all_folds: the gate's all-folds ratio per seed, and the no-descriptor arm's all-folds cost from seed to
    seed as (max - min) / mean. by_mesh: each arm's cost / heuristic per seed, and the shift between the
    arms' means against the no-descriptor arm's width. A gain no larger than the spread may be noise."""
    seeds = [str(s) for s in seeds]
    control = {s: sum(total(costs["no_descriptor"][m], [s], "model") for m in meshes) for s in seeds}
    arm = {s: sum(total(costs["conditioned"][m], [s], "model") for m in meshes) for s in seeds}
    gain = 1.0 - sum(arm.values()) / sum(control.values())
    spread = (max(control.values()) - min(control.values())) / (sum(control.values()) / len(control))
    by_mesh = {}
    for mesh in meshes:
        ratios = {name: [total(costs[name][mesh], [s], "model") / total(costs[name][mesh], [s], "heuristic") for s in seeds]
                  for name in ARMS}
        width = max(ratios["no_descriptor"]) - min(ratios["no_descriptor"])
        shift = float(np.mean(ratios["no_descriptor"]) - np.mean(ratios["conditioned"]))
        by_mesh[mesh] = {"no_descriptor": ratios["no_descriptor"], "conditioned": ratios["conditioned"], "width": width,
                         "shift": shift, "shift_inside_width": abs(shift) <= width}
    return {"gain": gain, "control_spread": spread, "gain_inside_spread": gain <= spread,
            "ratio_per_seed": {s: arm[s] / control[s] for s in seeds},
            "seeds_better": sum(arm[s] < control[s] for s in seeds), "by_mesh": by_mesh}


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
    """Idea 09's label trees for each mesh, on the poses of its dataset. A view index must be the same
    camera direction on every mesh, or the report's never-seen-direction column would be false."""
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


def descriptors() -> Stage:
    """Plan Stage 2 Item 2: each mesh's raw descriptor, and per fold the training meshes' mean and std
    and every mesh's z against them."""
    def fn(ctx: Context):
        _require_training()
        cfg = TC.load_config()
        raw = {name: TC.descriptor(Path(path)) for name, path in ctx.out["mesh_paths"].items()}
        folds: Dict[str, Dict] = {}
        for fold in FOLDS:
            norm = TC.fit_normalization(fold.train, raw, cfg.min_std)
            z = {name: norm.apply(raw[name]).tolist() for name in raw}
            folds[fold.held_out] = {"mean": norm.mean.tolist(), "std": norm.std.tolist(), "z": z}
            ctx.metrics[f"held_out_max_abs_z_{fold.held_out}"] = round(float(np.abs(z[fold.held_out]).max()), 4)
        path = ctx.stage_dir / "descriptors.json"
        path.write_text(json.dumps({"features": cfg.features, "raw": {n: v.tolist() for n, v in raw.items()}, "folds": folds}, indent=1),
                        encoding="utf-8")
        return {"descriptor_features": list(cfg.features), "descriptor_folds": folds}
    return Stage("descriptors", fn, "eight geometry descriptors per mesh; normalized per fold on its training meshes only")


def train_folds() -> Stage:
    """Plan Stage 2 Items 1 and 3: both arms per fold and seed, on the four training meshes' training
    views. The no-descriptor arm is idea 50's: idea 48's trainer at weight 1.0, on the same pool, so it writes
    the same graph as idea 50 when both use the same recorded tools. It is retrained here (plan section 2,
    own control), not read from idea 50's outputs. The held-out mesh's batches are read after training, for
    the accuracy line only, and only the held-out mesh's z goes into its graph."""
    def fn(ctx: Context):
        _require_training()
        hier, meshes, norms = ctx.out["hier"], ctx.out["mesh_paths"], ctx.out["descriptor_folds"]
        train_views, heldout_views = P.split_views(ctx.p["views"], ctx.p["views_holdout"], CFG.split_seed)
        by_mesh = {name: T.load_batches(Path(hier[name]), Path(meshes[name]), _all_views(ctx)) for name in hier}
        entries = {name: P.manifest_entry(name, Path(meshes[name]), Path(hier[name])) for name in hier}
        models: Dict[str, Dict[str, Dict[str, str]]] = {arm: {} for arm in ARMS}
        manifests: Dict[str, str] = {}
        for fold in FOLDS:
            held = fold.held_out
            manifest = P.fold_manifest(fold, entries)
            P.assert_no_mesh_leak(fold, manifest)
            path = ctx.stage_dir / held / "manifest.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({**manifest, "train_views": train_views, "heldout_views": heldout_views,
                                        "normalization": norms[held]}, indent=1), encoding="utf-8")
            manifests[held] = po.sha256_file(path)
            z = {name: np.asarray(norms[held]["z"][name]) for name in hier}
            plain = {name: {v: by_mesh[name][v] for v in train_views} for name in fold.train}
            plain_unseen = {name: {v: by_mesh[name][v] for v in heldout_views} for name in fold.train}
            pool = P.pool_by_mesh(fold, plain)
            unseen_direction = P.pool_by_mesh(fold, plain_unseen)
            cond_pool = P.pool_by_mesh(fold, {name: TC.conditioned_batches(plain[name], z[name]) for name in fold.train})
            cond_unseen = P.pool_by_mesh(fold, {name: TC.conditioned_batches(plain_unseen[name], z[name]) for name in fold.train})
            cond_held = TC.conditioned_batches(by_mesh[held], z[held])
            for arm in ARMS:
                models[arm][held] = {}
            for seed in (int(s) for s in ctx.p["seeds"]):
                tag = f"{held}_seed{seed}"
                graph = ctx.stage_dir / held / f"seed{seed}" / "no_descriptor.onnx"
                model, info = T.train(pool, {key: 1.0 for key in pool}, seed=seed, epochs=ctx.p["epochs"], out_path=graph)
                ctx.metrics[f"axis_accuracy_held_out_mesh_no_descriptor_{tag}"] = round(T.heldout_axis_accuracy(model, by_mesh[held]), 5)
                ctx.metrics[f"axis_accuracy_training_meshes_heldout_views_no_descriptor_{tag}"] = round(T.heldout_axis_accuracy(model, unseen_direction), 5)
                models["no_descriptor"][held][str(seed)] = str(graph)
                print(f"no_descriptor, held out {held} seed {seed}: {info['views']} views, "
                      f"loss {info['first_loss']:.4f} -> {info['final_loss']:.4f}", flush=True)

                graph = ctx.stage_dir / held / f"seed{seed}" / "conditioned.onnx"
                model, info = TC.train(cond_pool, seed=seed, epochs=ctx.p["epochs"])
                TC.export_graph(model, z[held], graph)
                ctx.metrics[f"axis_accuracy_held_out_mesh_conditioned_{tag}"] = round(T.heldout_axis_accuracy(model, cond_held), 5)
                ctx.metrics[f"axis_accuracy_training_meshes_heldout_views_conditioned_{tag}"] = round(T.heldout_axis_accuracy(model, cond_unseen), 5)
                models["conditioned"][held][str(seed)] = str(graph)
                print(f"conditioned, held out {held} seed {seed}: {info['views']} views, "
                      f"loss {info['first_loss']:.4f} -> {info['final_loss']:.4f}", flush=True)
        return {"models": models, "manifest_sha256": manifests, "train_views": train_views, "heldout_views": heldout_views}
    return Stage("train", fn, "both arms per fold and seed, on the other four meshes' training views")


def eval_folds() -> Stage:
    """Plan Stage 2 Item 3: each model on its held-out mesh, every view, by nosp_recursive_eval, which also
    traces that mesh's heuristic and label tree on the same rays with the .hier's Ct and Ci."""
    def fn(ctx: Context):
        exe = S.require_binary("nosp_recursive_eval.exe", "recursive-node-wise-predictor")
        costs: Dict[str, Dict] = {arm: {} for arm in ARMS}
        provenance = []
        path = ctx.stage_dir / "costs.json"
        for fold in FOLDS:
            name = fold.held_out
            for arm in ARMS:
                costs[arm][name] = {}
                for seed, graph in ctx.out["models"][arm][name].items():
                    proc = fc.run([exe, "--hier", ctx.out["hier"][name], "--mesh", ctx.out["mesh_paths"][name], "--onnx", graph,
                                   "--levels", str(CFG.levels), "--baseline-levels", str(CFG.baseline_levels),
                                   "--rays", str(ctx.p["rays"]), "--latency-repeats", "1"],
                                  log=ctx.stage_dir / f"{arm}_{name}_seed{seed}.log")
                    records = {int(r["view"]): r for r in parse_view_records(proc.stdout)}
                    _same_views(records, _all_views(ctx), f"{arm} {name} seed {seed}")
                    costs[arm][name][seed] = {str(v): {"model": float(r["cost_depth2"]), "heuristic": float(r["cost_heuristic"]),
                                                       "labels": float(r["cost_label"])} for v, r in records.items()}
                    provenance.append({"csv": str(path), "onnx": graph, "mode": "tree", "rows": len(records),
                                       "model_sha256": po.sha256_file(Path(graph)),
                                       "train_dataset_sha256": ctx.out["manifest_sha256"][name],
                                       "eval_dataset_sha256": po.sha256_file(Path(ctx.out["hier"][name]))})
            runs = {f"{arm} seed {seed}": costs[arm][name][seed] for arm in ARMS for seed in costs[arm][name]}
            check_same_reference(runs, "heuristic", name)
            check_same_reference(runs, "labels", name)
        path.write_text(json.dumps(costs), encoding="utf-8")
        return {"costs": str(path), "gate_provenance": provenance}
    return Stage("eval", fn, "nosp_recursive_eval: both arms and the heuristic on the held-out mesh, every view")


def vs_sah() -> Stage:
    """Reported, not gated. Each model's trees on its held-out mesh, autoregressively, by the deployed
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
        scored: Dict[str, Dict] = {arm: {} for arm in ARMS}
        trees: Dict[str, Dict] = {arm: {} for arm in ARMS}
        provenance = list(ctx.out["gate_provenance"])
        for fold in FOLDS:
            name = fold.held_out
            dataset = Path(ctx.out["datasets"][name])
            walk = H.tree_walker(_walk_exe(), dataset, ctx.stage_dir / "walks")
            for arm in ARMS:
                scored[arm][name], trees[arm][name] = {}, {}
                for seed, graph in ctx.out["models"][arm][name].items():
                    tag = f"{arm}_{name}_seed{seed}"
                    rows = H.rows_of(H.rollout(views_all, H.model_chooser(H.StepSession(Path(graph))), CFG.levels, walk, tag))
                    trees[arm][name][seed] = rows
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
                    scored[arm][name][seed] = {str(v): row for v, row in views.items()}
                    provenance.append(prov.__dict__)
            check_same_reference({f"{arm} seed {seed}": scored[arm][name][seed] for arm in ARMS for seed in scored[arm][name]}, "sah", name)
        scored_path, trees_path = ctx.stage_dir / "vs_sah.json", ctx.stage_dir / "trees.json"
        scored_path.write_text(json.dumps(scored), encoding="utf-8")
        trees_path.write_text(json.dumps(trees), encoding="utf-8")
        return {"vs_sah": str(scored_path), "trees": str(trees_path), "prediction_provenance": provenance}
    return Stage("vs_sah", fn, "nosp_pred_eval tree mode on the held-out mesh: each arm and SAH below it against plain SAH (reported only)")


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
            for arm in ARMS:
                for seed in ctx.out["models"][arm][name]:
                    tag = f"{arm}_{name}_seed{seed}"
                    csv_path = ctx.stage_dir / f"{tag}.csv"
                    H.write_rows(csv_path, trees[arm][name][seed])
                    proc = fc.run([exe, "parity", "--dataset", dataset, "--rows", csv_path, "--max-views", str(ctx.p["parity_views"]),
                                   "--samples", str(ctx.p["parity_samples"])], log=ctx.stage_dir / f"{tag}.log")
                    fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
                    rays += int(fields["rays"])
                    hits += int(fields["hits"])
                    mismatches += int(fields["mismatches"])
                    for view, records in walk(trees[arm][name][seed], _all_views(ctx), tag).items():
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
        names, seeds = [fold.held_out for fold in FOLDS], [str(s) for s in ctx.p["seeds"]]
        rows = gate_rows(costs, names, seeds)
        result = GATE_SPEC.evaluate(rows, expected=len(FOLDS))
        noise = seed_spread(costs, names, seeds)
        all_folds = rows[0][RATIO_NO_DESCRIPTOR]
        ctx.metrics["ratio_vs_no_descriptor_all_folds"] = round(all_folds, 5)
        ctx.metrics["all_folds_gain"] = round(noise["gain"], 5)
        ctx.metrics["all_folds_control_seed_spread"] = round(noise["control_spread"], 5)
        ctx.metrics["all_folds_gain_inside_seed_spread"] = float(noise["gain_inside_spread"])

        control_total = {m: total(costs["no_descriptor"][m], seeds, "model") for m in names}
        gate_table, seed_table, spread_table, sah_table, z_table = [], [], [], [], []
        units_below_heuristic = {arm: 0 for arm in ARMS}
        sah_by_mesh = {arm: [] for arm in ARMS}
        for one in rows:
            mesh = one["mesh"]
            ctx.metrics[f"ratio_vs_heuristic_{mesh}"] = round(one[P.RATIO_METRIC], 5)
            ctx.metrics[f"ratio_vs_no_descriptor_this_mesh_{mesh}"] = round(one["ratio_vs_no_descriptor_this_mesh"], 5)
            gate_table.append(f"| {mesh} | {one[P.RATIO_METRIC]:.5f} | {one[RATIO_NO_DESCRIPTOR]:.5f} | "
                              f"{'pass' if GATE_SPEC.unit_passes(one) else 'fail'} | {one['ratio_vs_no_descriptor_this_mesh']:.5f} | "
                              f"{control_total[mesh] / sum(control_total.values()):.3f} |")
            spread = noise["by_mesh"][mesh]
            spread_table.append(f"| {mesh} | {min(spread['no_descriptor']):.4f} - {max(spread['no_descriptor']):.4f} | "
                                f"{min(spread['conditioned']):.4f} - {max(spread['conditioned']):.4f} | {spread['shift']:+.4f} | "
                                f"{'yes' if spread['shift_inside_width'] else 'no'} |")
            ctx.metrics[f"no_descriptor_seed_width_{mesh}"] = round(spread["width"], 5)
            ctx.metrics[f"shift_inside_seed_width_{mesh}"] = float(spread["shift_inside_width"])
            z = np.asarray(ctx.out["descriptor_folds"][mesh]["z"][mesh])
            top = int(np.abs(z).argmax())
            z_table.append(f"| {mesh} | {float(np.abs(z).max()):.2f} | {ctx.out['descriptor_features'][top]} |")
            for arm in ARMS:
                pooled_cost = sum(P.pooled(column(sah_runs[arm][mesh][s], "cost")) for s in seeds)
                pooled_sah = sum(P.pooled(column(sah_runs[arm][mesh][s], "sah")) for s in seeds)
                sah_by_mesh[arm].append(f"{mesh} {pooled_cost / pooled_sah:.4f}")
            for seed in seeds:
                tag = f"{mesh}_seed{seed}"
                run = {arm: column(costs[arm][mesh][seed], "model") for arm in ARMS}
                heuristic = column(costs["conditioned"][mesh][seed], "heuristic")
                ratio = {arm: P.pooled(run[arm]) / P.pooled(heuristic) for arm in ARMS}
                paired = P.pooled(run["conditioned"]) / P.pooled(run["no_descriptor"])
                paired_unseen = P.pooled(run["conditioned"], heldout_views) / P.pooled(run["no_descriptor"], heldout_views)
                better = sum(run["conditioned"][v] < run["no_descriptor"][v] for v in run["conditioned"])
                for arm in ARMS:
                    units_below_heuristic[arm] += ratio[arm] < float(GATE_SPEC.criteria[0].threshold)
                    ctx.metrics[f"{arm}_ratio_vs_heuristic_{tag}"] = round(ratio[arm], 5)
                ctx.metrics[f"conditioned_vs_no_descriptor_{tag}"] = round(paired, 5)
                seed_table.append(f"| {mesh} | {seed} | {ratio['no_descriptor']:.5f} | {ratio['conditioned']:.5f} | {paired:.5f} | {paired_unseen:.5f} | "
                                  f"{better} / {len(run['conditioned'])} | {ctx.metrics[f'axis_accuracy_held_out_mesh_no_descriptor_{tag}']:.4f} | "
                                  f"{ctx.metrics[f'axis_accuracy_held_out_mesh_conditioned_{tag}']:.4f} |")
                sah = {arm: P.pooled(column(sah_runs[arm][mesh][seed], "cost")) / P.pooled(column(sah_runs[arm][mesh][seed], "sah")) for arm in ARMS}
                degenerate = {arm: sum(int(r["degenerate"]) > 0 for r in sah_runs[arm][mesh][seed].values()) for arm in ARMS}
                for arm in ARMS:
                    ctx.metrics[f"{arm}_vs_sah_{tag}"] = round(sah[arm], 5)
                sah_table.append(f"| {mesh} | {seed} | {sah['no_descriptor']:.5f} | {sah['conditioned']:.5f} | "
                                 f"{degenerate['no_descriptor']} / {degenerate['conditioned']} of {len(sah_runs['conditioned'][mesh][seed])} |")
        per_seed = ", ".join(f"seed {s} {r:.5f}" for s, r in noise["ratio_per_seed"].items())
        units = len(names) * len(seeds)
        if noise["gain"] <= 0.0:
            reading = f"The conditioned arm cost no less than the no-descriptor arm over all folds (gain {noise['gain']:+.5f})."
        elif noise["gain_inside_spread"]:
            reading = (f"The all-folds gain, {noise['gain']:+.5f}, is not larger than the no-descriptor arm's seed-to-seed spread, "
                       f"{noise['control_spread']:.5f}, so it may be noise.")
        else:
            reading = (f"The all-folds gain, {noise['gain']:+.5f}, is larger than the no-descriptor arm's seed-to-seed spread, "
                       f"{noise['control_spread']:.5f}.")
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"meshes: {P.mesh_names(CFG.meshes)}  ", f"seeds: {ctx.p['seeds']}  ",
                 f"views per mesh: {ctx.p['views']}, rays: {ctx.p['rays']}, predicted levels: {CFG.levels}, epochs: {ctx.p['epochs']}  ",
                 f"training views per training mesh: {len(ctx.out['train_views'])}; never trained on any mesh: {len(heldout_views)}  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} held-out mesh units pass**", "",
                 "## The gate (scorer: nosp_recursive_eval, both arms and the heuristic)", "",
                 "| held-out mesh | conditioned / heuristic (GATE) | conditioned / no-descriptor, all folds (GATE) | unit | "
                 "conditioned / no-descriptor, this mesh | this mesh's share of the no-descriptor all-folds cost |",
                 "|:---|---:|---:|:---|---:|---:|", *gate_table, "",
                 "A mesh's ratio pools its views and seeds. The all-folds ratio sums raw costs, so a mesh with a larger cost "
                 "counts for more; the last column shows how much. It is one number, so if it misses its threshold every unit fails.", "",
                 "## Per seed, and the noise to read a gain against (scorer: nosp_recursive_eval; reported, not gated)", "",
                 f"{reading} All-folds ratio per seed: {per_seed}; better on {noise['seeds_better']} of {len(seeds)} seeds. "
                 f"Mesh x seed units below the heuristic: no-descriptor {units_below_heuristic['no_descriptor']} / {units}, "
                 f"conditioned {units_below_heuristic['conditioned']} / {units}.", "",
                 "| held-out mesh | no-descriptor / heuristic, seed range | conditioned / heuristic, seed range | "
                 "mean improvement | improvement inside the no-descriptor range's width? |",
                 "|:---|---:|---:|---:|:---|", *spread_table, "",
                 "| held-out mesh | seed | no-descriptor / heuristic | conditioned / heuristic | conditioned / no-descriptor | "
                 "same, never-seen directions only | views better than no-descriptor | axis accuracy, no-descriptor | axis accuracy, conditioned |",
                 "|:---|---:|---:|---:|---:|---:|---:|---:|---:|", *seed_table, "",
                 "A view index is the same camera direction on every mesh, so the views the recipe's split keeps out of "
                 "training were never seen in any mesh. Axis accuracy is on the held-out mesh, against the labeler's axis.", "",
                 "## Against SAH (scorer: nosp_pred_eval; reported, not gated)", "",
                 "| held-out mesh | seed | no-descriptor / SAH | conditioned / SAH | degenerate views, no-descriptor / conditioned |",
                 "|:---|---:|---:|---:|---:|", *sah_table, "",
                 "**The gate does not compare against SAH**, so a PASS with these above 1.0 means the arm beat the longest-axis "
                 "heuristic and still cost more than a plain SAH tree. These costs are the predicted levels, then SAH below them. "
                 "The gate's costs stop at the predicted levels, so these columns do not compare with the ones above. nosp_pred_eval "
                 "ran as a forensic run, because a held-out mesh is by design not what the model trained on. A degenerate view has "
                 "a refused split, or none: SAH from that node down.", "",
                 "## How far each held-out mesh sits from its training meshes", "",
                 "| held-out mesh | largest abs z of its descriptor | feature |",
                 "|:---|---:|:---|", *z_table, "",
                 "Four training meshes give the model four descriptor values to learn from, and a large z is an extrapolation "
                 "beyond all of them. No z is clipped.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        note = (f"all-folds conditioned / no-descriptor {all_folds:.5f} (nosp_recursive_eval), gain {noise['gain']:+.5f}, "
                f"no-descriptor seed spread {noise['control_spread']:.5f}; "
                f"conditioned / SAH (nosp_pred_eval, reported, not gated): {'; '.join(sah_by_mesh['conditioned'])}; "
                f"no-descriptor / SAH: {'; '.join(sah_by_mesh['no_descriptor'])}; {PROVISIONAL}")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The configs and the pinned files are parameters so that editing any of them re-runs the flow.
        common=dict(datagen_seed=1337, seeds=[1337, 7, 42], config=json.loads(P.CONFIG.read_text(encoding="utf-8")),
                    descriptors=_RAW, pinned_sha256=pinned_sha256()),
        # Views, rays, epochs and held-out views are the control's (idea 50), per mesh.
        full=dict(views=240, rays=64, epochs=60, views_holdout=60, parity_views=8, parity_samples=1024),
        quick=dict(views=24, rays=16, seeds=[1337, 7], epochs=4, views_holdout=6, parity_views=2, parity_samples=64),
    ),
    stages=[datasets(), labels(), descriptors(), train_folds(), eval_folds(), vs_sah(), parity(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
