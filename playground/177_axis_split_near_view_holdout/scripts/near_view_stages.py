"""
Idea 177: the stages of the near-view flow. run_flow.py declares the pipeline (gate, parameters, order) and wraps
these; run_mesh_report.py runs the same stages on the reported-only meshes without a gate.

Every stage takes the pipeline's context (or run_mesh_report's stand-in with the same fields: idea, mode, p, out,
metrics, stage_dir, root, dataset_override) and returns its outputs. Every command a stage starts goes through
`run_tool`: a time limit of about twice the estimate and a stall check (configs/near_view.json "limits_s").

    dataset     ONE dense lattice per mesh (nosp_datagen), shared cache
    split       geometry only: pose dump -> training / validation / test directions, d and band per direction
    headroom    nosp_headroom_audit + the label grid: oracle against the best fixed plane per band; under 1 %
                in the near bands ends the flow FAIL before training (nothing to learn)
    train       train_near_view.py in its own process, CUDA only (anything else ends the flow ERROR)
    predict     the exported graphs' picks on the scored test views; lookup and fixed-plane picks
    score       nosp_pred_eval (rebuild and trace) in chunks; every arm on the same views and rays
    infer_time  single-view inference time on the processor, run alone
    report      bands, near views, old cap; the gate rows (build_report); run_flow.py decides from them
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
_scripts = Path(__file__).resolve().parent
for _p in (str(_shared), str(_scripts)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import band_score as BS  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import knn_lookup as K  # noqa: E402
import near_view_split as N  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_near_view as T  # noqa: E402
import watched_run as W  # noqa: E402
from dataset_preprocessor import NormalizationStats, normalize_poses, read_dataset  # type: ignore # noqa: E402
from pipeline import GateFailed, Incomplete  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "near_view.json"
CFG: Dict[str, Any] = json.loads(CONFIG.read_text(encoding="utf-8"))
GATE_CFG: Dict[str, Any] = CFG["gate"]
ARM_EARLY, ARM_FIXED = T.ARM_EARLY, T.ARM_FIXED
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # the repository's frozen cost weights
BASELINES = ("constant", "lookup", "oracle_check")


# -- helpers -------------------------------------------------------------------------------------------------

def limits_key(ctx: Any) -> str:
    return str(ctx.p.get("limits_key") or ctx.mode)


def limit(ctx: Any, name: str) -> Tuple[float, float]:
    """(time limit, stall limit) in seconds of one kind of command, for this run's mode."""
    value = CFG["limits_s"][limits_key(ctx)][name]
    return float(value[0]), float(value[1])


def split_cfg(ctx: Any) -> Dict[str, Any]:
    return CFG["split"]["quick" if ctx.mode == "quick" else "full"]


def shell_list(ctx: Any) -> List[str]:
    return [s for s in str(ctx.p["shells"]).split(",") if s.strip()]


def mesh_info(ctx: Any) -> Dict[str, Any]:
    name = str(ctx.p["mesh"])
    if name not in CFG["meshes"]:
        raise fc.StepFailed(f"unknown mesh {name!r}; configs/near_view.json lists {sorted(CFG['meshes'])}")
    info = dict(CFG["meshes"][name])
    info["name"] = name
    info["abs"] = fc.REPO / info["path"]
    if not info["abs"].is_file():
        raise fc.StepFailed(f"mesh file not found: {info['abs']}")
    return info


def run_tool(cmd: Sequence, *, log: Path, limits: Tuple[float, float], ok_codes: Sequence[int] = (0,),
             watch: Sequence[Path] = (), live: bool = False) -> W.Result:
    """One command with its time limit and stall check; the launched binary goes into the flow's binary ledger.
    A stop (limit, stall) or a wrong exit code is a failed step: the flow ends ERROR."""
    fc._record_binary(str(cmd[0]))  # noqa: SLF001 -- the ledger flow_common.run keeps; this runner replaces run
    try:
        return W.run_watched(cmd, log=log, timeout_s=limits[0], stall_s=limits[1], cwd=fc.REPO, ok_codes=ok_codes,
                             watch=watch, live=live)
    except W.RunFailed as exc:
        raise fc.StepFailed(str(exc)) from exc


def load_records(ctx: Any) -> Tuple[Any, np.ndarray]:
    header, records = read_dataset(Path(ctx.out["dataset"]))
    if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(len(records))).all():
        raise fc.StepFailed("the dataset's view ids are not its row numbers; picks would go to the wrong views")
    return header, records


def load_split(ctx: Any) -> Dict[str, Any]:
    return json.loads(Path(ctx.out["split"]).read_text(encoding="utf-8"))


def scored_views(split: Mapping[str, Any]) -> Dict[str, np.ndarray]:
    """Per band, the scored test views (every distance of every scored direction)."""
    return {band: N.views_of(np.asarray(ids, np.int64), split["directions"], split["shells"])
            for band, ids in split["scored_directions"].items()}


def near_band_names(ctx: Any, split: Mapping[str, Any]) -> List[str]:
    return list(split["band_names"])[:int(split_cfg(ctx)["near_band_count"])]


def near_max_deg(ctx: Any) -> float:
    sc = split_cfg(ctx)
    return float(sc["band_edges_deg"][int(sc["near_band_count"]) - 1])


def _concat(parts: Sequence[np.ndarray]) -> np.ndarray:
    parts = [np.asarray(p, np.int64) for p in parts if len(p)]
    return np.sort(np.concatenate(parts)) if parts else np.empty(0, np.int64)


# -- 1. dataset ----------------------------------------------------------------------------------------------

def stage_dataset(ctx: Any) -> Dict[str, Any]:
    """ONE collection per mesh holds the training, validation and test views (nosp_pred_eval needs the training
    and the scoring dataset to be one file). Cached by its parameters; reused only when made by this build."""
    mesh = mesh_info(ctx)
    if ctx.dataset_override is not None:
        given = Path(ctx.dataset_override).resolve()
        if not given.is_file():
            raise fc.StepFailed(f"--dataset not found: {given}")
        print(f"using the given dataset: {given}")
        fc._record_dataset(given, "given")  # noqa: SLF001
        return {"dataset": str(given), "mesh": str(mesh["abs"]), "collect_seconds": 0.0}
    exe = S.require_binary("nosp_datagen.exe", "the collector (repository build)")
    p = ctx.p
    tag = f"{mesh['tag']}_v{p['views']}_r{p['rays']}_seed{p['datagen_seed']}_shells{str(p['shells']).replace(',', '-')}"
    out = S.CACHE / f"{tag}.nospds"
    prov, stamp = Path(str(out) + ".provenance.json"), Path(str(out) + ".datagen_sha256")
    complete = out.is_file() and prov.is_file() and '"complete": true' in prov.read_text(encoding="utf-8")
    if complete and stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == fc.sha256_file(exe):
        print(f"dataset already collected by this nosp_datagen build, reusing: {out}")
        fc._record_dataset(out, "cached")  # noqa: SLF001
        return {"dataset": str(out), "mesh": str(mesh["abs"]), "collect_seconds": 0.0}
    out.parent.mkdir(parents=True, exist_ok=True)
    got = run_tool([exe, "--out", out, "--mesh", mesh["path"], "--views", p["views"], "--rays", p["rays"],
                    "--seed", p["datagen_seed"], "--radius-scales", p["shells"]],
                   log=ctx.stage_dir / "datagen.log", limits=limit(ctx, "collect"),
                   watch=[out, Path(str(out) + ".ckpt")])
    stamp.write_text(fc.sha256_file(exe) + "\n", encoding="utf-8")
    fc._record_dataset(out, "generated")  # noqa: SLF001
    ctx.metrics["collect_seconds"] = round(got.seconds, 1)
    return {"dataset": str(out), "mesh": str(mesh["abs"]), "collect_seconds": float(got.seconds)}


# -- 2. split ------------------------------------------------------------------------------------------------

def stage_split(ctx: Any) -> Dict[str, Any]:
    """Geometry only: the pose dump of the collector, never a cost. Refuses a leak, thin gate data, a view used
    twice, a dataset that does not hold exactly the dumped poses."""
    sc = split_cfg(ctx)
    mesh = mesh_info(ctx)
    directions, shells = int(ctx.p["views"]), len(shell_list(ctx))
    ds = Path(ctx.out["dataset"])
    prov = json.loads(Path(str(ds) + ".provenance.json").read_text(encoding="utf-8"))
    if abs(prov["ct"] - EXPECTED_CT) > 1e-6 or abs(prov["ci"] - EXPECTED_CI) > 1e-6:
        raise fc.StepFailed(f"{ds.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; every arm must use "
                            f"Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
    _, records = load_records(ctx)
    if int(prov["orbit_view_count"]) != directions or len(records) != directions * shells:
        raise fc.StepFailed(f"{ds.name} has {prov['orbit_view_count']} directions and {len(records)} views; this "
                            f"flow needs {directions} directions x {shells} distances")

    exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
    dump = ctx.stage_dir / "poses.csv"
    run_tool([exe, "--dump-poses", dump, "--mesh", mesh["path"], "--views", directions,
              "--radius-scales", ctx.p["shells"], "--seed", ctx.p["datagen_seed"]],
             log=ctx.stage_dir / "dump_poses.log", limits=limit(ctx, "dump_poses"))
    dirs = N.read_dump_directions(dump, directions)
    shell_error = N.shell_direction_error_deg(dump, directions)
    if shell_error > 0.01:
        raise fc.StepFailed(f"the distances do not share their directions (largest difference {shell_error:.4f} "
                            "degrees): a view is not shell * directions + direction")
    dumped = N.read_dump_positions(dump)
    recorded = np.stack([records["pose"]["posX"], records["pose"]["posY"], records["pose"]["posZ"]], axis=1).astype(np.float64)
    scale = float(np.abs(dumped).max())
    if dumped.shape != recorded.shape or float(np.abs(dumped - recorded).max()) > 1e-4 * scale:
        raise fc.StepFailed(f"{ds.name} does not hold the dumped poses in the dumped order; the split would be of "
                            "other views")

    split = N.split_near_view(dirs, train_target=sc["train_target"], hole_count=sc["hole_count"],
                              hole_radius_deg=sc["hole_radius_deg"], hole_min_separation_deg=sc["hole_min_separation_deg"],
                              band_edges_deg=sc["band_edges_deg"], val_fraction=sc["val_fraction"],
                              val_max_deg=sc["val_max_deg"], seed=sc["seed"])
    scored = N.split_scored_directions(split, sc["max_scored_per_band"], int(sc["seed"]) + 1)
    names = list(split["band_names"])
    near = names[:int(sc["near_band_count"])]
    problems = N.refusals(split, scored, directions=directions, shells=shells, near_bands=near,
                          min_near_directions=sc["min_near_directions"], min_band_directions=sc["min_band_directions"],
                          required_bands=sc["required_bands"])
    lo, hi = (float(x) for x in sc["train_spacing_range_deg"])
    if not lo <= split["train_spacing_deg"] <= hi:
        problems.append(f"the training directions are {split['train_spacing_deg']:.2f} degrees apart (median), outside "
                        f"{lo:g}..{hi:g}")
    counts = N.band_counts(split)
    role = np.asarray(split["role"])
    ctx.metrics["train_directions"] = float((role == N.TRAIN).sum())
    ctx.metrics["val_directions"] = float((role == N.VAL).sum())
    ctx.metrics["train_spacing_deg"] = round(float(split["train_spacing_deg"]), 3)
    for name in names:
        ctx.metrics[f"test_directions_band_{name}"] = float(counts[name])
    lines = [f"# {ctx.idea.name} - split by geometry ({ctx.mode} run, mesh {mesh['name']})", "",
             f"{directions} directions x {shells} distances. Training: {int((role == N.TRAIN).sum())} directions "
             f"({int((role == N.TRAIN).sum()) * shells} views), median spacing {split['train_spacing_deg']:.2f} degrees "
             f"(lattice {split['lattice_spacing_deg']:.2f}). Validation: {int((role == N.VAL).sum())} directions closer "
             f"than {sc['val_max_deg']:g} degrees to a trained one, never tested. Holes: {sc['hole_count']} discs of "
             f"{sc['hole_radius_deg']:g} degrees.", "",
             "| band (degrees to the nearest trained direction) | test directions | scored directions | scored views |",
             "|---|---:|---:|---:|"]
    lines += [f"| {name} | {counts[name]} | {len(scored[name])} | {len(scored[name]) * shells} |" for name in names]
    lines += ["", f"Near views (the gate): bands {', '.join(near)}, pooled.", ""]
    thin = [f"{name} ({counts[name]})" for name in names if counts[name] < int(sc["min_band_directions"])]
    if thin:
        lines += [f"Bands with fewer than {sc['min_band_directions']} test directions (reported with wide ranges, "
                  f"or empty): {', '.join(thin)}.", ""]
    if problems:
        lines += ["## REFUSED", ""] + [f"- {p}" for p in problems] + [""]
    (ctx.stage_dir / "split_report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    if problems:
        raise fc.StepFailed("the split is refused: " + "; ".join(problems))
    path = ctx.stage_dir / "split.json"
    path.write_text(json.dumps(N.to_json(split, scored, directions=directions, shells=shells)), encoding="utf-8")
    dirs_path = ctx.stage_dir / "directions.npy"
    np.save(dirs_path, dirs)
    return {"split": str(path), "unit_directions": str(dirs_path)}


# -- 3. headroom ---------------------------------------------------------------------------------------------

def stage_headroom(ctx: Any) -> Dict[str, Any]:
    """What is there to learn, per band: the oracle (measured best cell per view) against the best fixed plane of
    the training views, both from the label grid. Under the minimum in the near bands: FAIL, no training."""
    prefix = ctx.stage_dir / "headroom_audit"
    exe = S.require_binary("nosp_headroom_audit.exe", "the headroom audit (repository build)")
    got = run_tool([exe, "--dataset", ctx.out["dataset"], "--out", prefix, "--group-by-radius"],
                   log=ctx.stage_dir / "audit.log", limits=limit(ctx, "audit"), ok_codes=(0, 5))
    _, records = load_records(ctx)
    split = load_split(ctx)
    directions, shells = int(split["directions"]), int(split["shells"])
    costs = np.asarray(records["costVector"], np.float64)
    sah = np.asarray(records["sahCost"], np.float64)
    best = np.asarray(records["bestCost"], np.float64)
    train_views = np.asarray(split["train_views"], np.int64)
    cell = K.best_constant_cell(costs[train_views], sah[train_views])
    fixed = K.constant_cost(costs, sah, cell)

    band_of = np.asarray(split["band"], np.int64)
    test_dirs = np.asarray(split["test_directions"], np.int64)
    names = list(split["band_names"])
    near = near_band_names(ctx, split)
    regions = {name: test_dirs[band_of[test_dirs] == i] for i, name in enumerate(names)}
    regions["near"] = _concat([regions[b] for b in near])
    table: Dict[str, Dict[str, float]] = {}
    for name, dir_ids in regions.items():
        views = N.views_of(dir_ids, directions, shells)
        if not len(views):
            table[name] = {"directions": 0, "views": 0}
            continue
        table[name] = {"directions": int(len(dir_ids)), "views": int(len(views)),
                       "oracle_gain_vs_fixed_plane_pct": 100.0 * (1.0 - BS.pooled_ratio(best[views], fixed[views])),
                       "oracle_gain_vs_sah_pct": 100.0 * (1.0 - BS.pooled_ratio(best[views], sah[views])),
                       "fixed_plane_vs_sah": BS.pooled_ratio(fixed[views], sah[views])}
    near_gain = table["near"].get("oracle_gain_vs_fixed_plane_pct", float("nan"))
    ctx.metrics["near_oracle_gain_vs_fixed_plane_pct"] = round(float(near_gain), 4)
    ctx.metrics["constant_cell"] = float(cell)
    axis, t = K.candidate_params(cell)
    lines = [f"# {ctx.idea.name} - headroom per band ({ctx.mode} run)", "",
             f"Best fixed plane of the training views: cell {cell} (axis {axis}, t {t:g}). Label grid, all test "
             "directions of each band (not only the scored ones).", "",
             "| band | test directions | views | oracle's gain over the fixed plane (%) | oracle's gain over SAH (%) | fixed plane / SAH |",
             "|---|---:|---:|---:|---:|---:|"]
    for name, row in table.items():
        if not row["views"]:
            lines.append(f"| {name} | 0 | 0 | no views | no views | no views |")
        else:
            lines.append(f"| {name} | {row['directions']} | {row['views']} | {row['oracle_gain_vs_fixed_plane_pct']:.3f} | "
                         f"{row['oracle_gain_vs_sah_pct']:.3f} | {row['fixed_plane_vs_sah']:.5f} |")
    lines += ["", f"Whole-dataset audit by nosp_headroom_audit: `{prefix}.md` "
                  f"({'learnable' if got.returncode == 0 else 'NOTHING TO LEARN (exit 5)'}; reported only).", ""]
    (ctx.stage_dir / "headroom.md").write_text("\n".join(lines), encoding="utf-8")
    (ctx.stage_dir / "headroom.json").write_text(json.dumps(table, indent=2), encoding="utf-8")
    print("\n".join(lines))
    minimum = float(CFG["headroom"]["min_near_gain_pct"])
    if not np.isfinite(near_gain) or near_gain < minimum:
        raise GateFailed(f"near-band headroom is {near_gain:.3f} % (oracle against the best fixed plane), under "
                         f"{minimum:g} %: nothing to learn, no training", dict(ctx.metrics))
    return {"constant_cell": int(cell), "headroom": str(ctx.stage_dir / "headroom.json"),
            "audit_report": str(prefix) + ".md", "learnable": got.returncode == 0}


# -- 4. train ------------------------------------------------------------------------------------------------

def stage_train(ctx: Any) -> Dict[str, Any]:
    """The trainer in its own process, on CUDA. Not CUDA (or the CPU switch set) ends the flow ERROR: there is no
    CPU fallback and nothing is trained."""
    for module in ("torch", "onnx", "onnxruntime"):
        if importlib.util.find_spec(module) is None:
            raise Incomplete(f"{module} is not installed in the flow interpreter; nothing to train or run")
    try:
        T.refuse_cpu_env()
    except T.CpuTrainingRefused as exc:
        raise fc.StepFailed(f"training refused: {exc}") from exc
    seeds = [int(s) for s in ctx.p["seeds"]]
    runs = ctx.stage_dir / "runs"
    cmd: List[Any] = [fc.PY, IDEA / "scripts" / "train_near_view.py", "--dataset", ctx.out["dataset"],
                      "--split", ctx.out["split"], "--config", IDEA / CFG["train"]["config"],
                      "--seeds", ",".join(str(s) for s in seeds), "--out-dir", runs]
    if ctx.mode == "quick":
        rule = CFG["train"]["quick_rule"]
        cmd += ["--min-epochs", rule["min_epochs"], "--window", rule["window"], "--patience", rule["patience"],
                "--max-epochs", rule["max_epochs"]]
    if not CFG["train"]["fixed_arm"]:
        cmd.append("--no-fixed-arm")
    got = run_tool(cmd, log=ctx.stage_dir / "train.log", limits=limit(ctx, "train"),
                   ok_codes=(0, T.EXIT_CPU_REFUSED), live=True)
    if got.returncode == T.EXIT_CPU_REFUSED:
        tail = (got.stdout.strip().splitlines() or ["?"])[-1]
        raise fc.StepFailed(f"training refused, the device is not CUDA: {tail}")
    summary_path = runs / "train_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    models: Dict[str, str] = {}
    try:
        T.require_cuda(summary["device"])
        for run in summary["runs"]:
            T.require_cuda({"device": run["device"], "cpu_fallback": False})
    except T.CpuTrainingRefused as exc:
        raise fc.StepFailed(f"a model was not trained on CUDA: {exc}") from exc
    if [int(r["seed"]) for r in summary["runs"]] != seeds:
        raise fc.StepFailed(f"the trainer wrote seeds {[r['seed'] for r in summary['runs']]}, the flow asked for {seeds}")
    for run in summary["runs"]:
        for arm, entry in run["onnx"].items():
            models[f"{arm}_seed{run['seed']}"] = entry["onnx"]
        ctx.metrics[f"kept_epoch_seed{run['seed']}"] = float(run["stop"]["best_epoch"])
        ctx.metrics[f"train_seconds_seed{run['seed']}"] = round(float(run["seconds"]), 1)
        ctx.metrics["parameters"] = float(run["parameters"])
    ctx.metrics["train_seconds_total"] = round(sum(float(r["seconds"]) for r in summary["runs"]), 1)
    return {"models": models, "train_summary": str(summary_path), "norm_stats": summary["norm_stats"],
            "train_device": summary["device"]["device"], "train_device_name": summary["device"].get("device_name")}


# -- 5. predict ----------------------------------------------------------------------------------------------

def stage_predict(ctx: Any) -> Dict[str, Any]:
    """Picks only. The network arms: the exported graph on the scored test views. The baselines: the best fixed
    plane and the nearest-trained-view lookup on the same views, and the measured best cell on a sample (a check
    that a cell id reaches the scorer as the plane the collector measured)."""
    header, records = load_records(ctx)
    if abs(float(header.t_min)) > 1e-6 or abs(float(header.t_step) - 1.0 / (K.OFFSETS_PER_AXIS - 1)) > 1e-6:
        raise fc.StepFailed(f"the dataset's offset grid starts at {header.t_min} with step {header.t_step}; the picks "
                            "assume t = step / 50")
    split = load_split(ctx)
    directions = int(split["directions"])
    per_band = scored_views(split)
    near = near_band_names(ctx, split)
    all_views = _concat(list(per_band.values()))
    near_views = _concat([per_band[b] for b in near])
    if len(np.unique(all_views)) != len(all_views) or not len(near_views):
        raise fc.StepFailed(f"{len(all_views)} scored views ({len(np.unique(all_views))} distinct), {len(near_views)} near")
    dataset = Path(ctx.out["dataset"])
    sha = po.sha256_file(dataset)
    poses = normalize_poses(records, NormalizationStats.load(ctx.out["norm_stats"]))

    predictions: Dict[str, str] = {}
    provenance: List[Dict[str, Any]] = []
    fixed_region_near = CFG["score"]["fixed_arm_region"] == "near"
    import infer_time as I  # the picks use the same CPU path as the timing

    for key, graph in ctx.out["models"].items():
        graph = Path(graph)
        if po.train_dataset_sha(graph) != sha:
            raise fc.StepFailed(f"{graph} is not bound to {dataset}")
        views = near_views if (key.startswith(ARM_FIXED) and fixed_region_near) else all_views
        out = ctx.stage_dir / f"pred_{key}.csv"
        prov = po.predict(graph, {I.INPUT_NAME: poses[views]}, [int(v) for v in views], I.decode_rows, mode="root",
                          out=out, eval_dataset=dataset)
        predictions[key] = prov.csv
        provenance.append(prov.__dict__)

    cell = int(ctx.out["constant_cell"])
    costs = np.asarray(records["costVector"], np.float64)
    unit_dirs = np.load(ctx.out["unit_directions"])
    step = max(1, len(all_views) // max(1, int(CFG["score"]["parity_views"])))
    sample = all_views[::step]
    winners = np.where(np.isfinite(costs[sample]), costs[sample], np.inf).argmin(axis=1)
    baseline_rows = {
        "constant": K.constant_rows([int(v) for v in all_views], cell),
        "lookup": K.lookup_rows(all_views, unit_dirs, split["train_directions"], directions,
                                np.asarray(records["bestAxis"], np.int64), np.asarray(records["bestT"], np.float64)),
        "oracle_check": [K.root_row(int(v), *K.candidate_params(int(c))) for v, c in zip(sample, winners)]}
    for name, rows in baseline_rows.items():
        out = ctx.stage_dir / f"pred_{name}.csv"
        po.write_predictions_csv(out, "root", rows, onnx=Path("none"), model_sha256=f"baseline:{name}",
                                 train_sha256=sha, eval_sha256=sha)
        predictions[name] = str(out)
    views_path = ctx.stage_dir / "scored_views.json"
    views_path.write_text(json.dumps({"bands": {b: v.tolist() for b, v in per_band.items()}, "near": near_views.tolist(),
                                      "all": all_views.tolist()}), encoding="utf-8")
    poses_path = ctx.stage_dir / "near_poses.npy"
    np.save(poses_path, poses[near_views])
    ctx.metrics["scored_views"] = float(len(all_views))
    ctx.metrics["scored_near_views"] = float(len(near_views))
    return {"predictions": predictions, "prediction_provenance": provenance, "scored_views": str(views_path),
            "near_poses": str(poses_path)}


# -- 6. score ------------------------------------------------------------------------------------------------

def _read_prediction_file(path: Path) -> Tuple[List[str], List[str]]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    head = [l for l in lines if l.startswith("#")]
    rows = [l for l in lines if l and not l.startswith("#")]
    return head, rows


def stage_score(ctx: Any) -> Dict[str, Any]:
    """One tool (nosp_pred_eval, root mode: rebuild and trace), the same views and rays for every arm. A call
    prints nothing until it ends, so each arm is scored in chunks: every chunk has its own time limit and the
    stage has one for all of them. Checked afterwards: every arm traced the same SAH tree per view, and the
    measured best cell's trace reproduces the dataset's best cost."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    chunk = int(CFG["score"]["chunk_views"])
    stage_limit = float(CFG["limits_s"][limits_key(ctx)]["score_stage"])
    per_call = limit(ctx, "score_chunk")
    started = time.monotonic()
    arms: Dict[str, Dict[str, Dict[str, float]]] = {}
    total_views = 0
    for name, csv_path in ctx.out["predictions"].items():
        head, rows = _read_prediction_file(Path(csv_path))
        folder = ctx.stage_dir / name
        folder.mkdir(parents=True, exist_ok=True)
        got: Dict[str, Dict[str, float]] = {}
        for k in range(0, len(rows), chunk):
            left = stage_limit - (time.monotonic() - started)
            if left <= 1.0:
                raise fc.StepFailed(f"scoring passed its stage limit of {stage_limit:.0f} s at arm {name}")
            part = folder / f"part{k // chunk:03d}.csv"
            part.write_text("\n".join(head + rows[k:k + chunk]) + "\n", encoding="utf-8")
            prefix = folder / f"part{k // chunk:03d}"
            cap = min(per_call[0], left)
            proc = run_tool([exe, "--labels", ctx.out["dataset"], "--predictions", part, "--out", prefix,
                             "--mesh", ctx.out["mesh"], "--split-name", f"{name} part {k // chunk}"],
                            log=folder / f"part{k // chunk:03d}.log", limits=(cap, min(per_call[1], cap)),
                            ok_codes=(0, 1, 3))
            if proc.returncode == 3:
                tail = (proc.stdout.strip().splitlines() or ["?"])[-1]
                raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
            with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    got[str(int(r["view_id"]))] = {"cost": float(r["pred_cost"]), "sah": float(r["sah_cost_rebuilt"]),
                                                   "opt": float(r["opt_cost"]), "degenerate": int(r["degenerate"])}
        wanted = {row.split(",")[0] for row in rows}
        if set(got) != wanted:
            raise fc.StepFailed(f"{name} was not scored on exactly its views ({len(got)} of {len(wanted)})")
        arms[name] = got
        total_views += len(got)
    seconds = time.monotonic() - started

    reference = arms["constant"]
    for name, got in arms.items():
        for view, row in got.items():
            if row["sah"] != reference[view]["sah"]:
                raise fc.StepFailed(f"{name} view {view}: SAH {row['sah']} but {reference[view]['sah']} for the fixed "
                                    "plane: the arms did not trace the same rays")
    _, records = load_records(ctx)
    label = np.asarray(records["bestCost"], np.float64)
    worst = max(abs(row["cost"] - label[int(v)]) / label[int(v)] for v, row in arms["oracle_check"].items())
    ctx.metrics["oracle_trace_vs_label_max_rel_error"] = float(worst)
    if worst > float(CFG["score"]["label_parity_max_rel_error"]):
        raise fc.StepFailed(f"the measured best cell's trace differs from the dataset's best cost by {worst:.2e}: a "
                            "cell id did not reach the tool as the plane the collector measured")
    path = ctx.stage_dir / "arms.json"
    path.write_text(json.dumps(arms), encoding="utf-8")
    rate = {"view_scores": total_views, "seconds": round(seconds, 1), "seconds_per_view": seconds / max(1, total_views),
            "rays": int(ctx.p["rays"])}
    (ctx.stage_dir / "score_rate.json").write_text(json.dumps(rate, indent=2), encoding="utf-8")
    ctx.metrics["score_seconds"] = rate["seconds"]
    ctx.metrics["score_view_scores"] = float(total_views)
    return {"arms": str(path), "score_rate": rate}


# -- 7. inference timing -------------------------------------------------------------------------------------

def stage_infer_time(ctx: Any) -> Dict[str, Any]:
    """Single-view inference time of the gated arm's graphs on the processor (where the answer is used), one after
    the other, nothing else running in this flow meanwhile. Reported; no speed claim rests on it."""
    quick = ctx.mode == "quick"
    calls = int(CFG["inference"]["quick_calls" if quick else "calls"])
    warmup = int(CFG["inference"]["quick_warmup" if quick else "warmup"])
    rows = []
    for seed in ctx.p["seeds"]:
        graph = ctx.out["models"][f"{GATE_CFG['arm']}_seed{seed}"]
        out = ctx.stage_dir / f"timing_seed{seed}.json"
        run_tool([fc.PY, IDEA / "scripts" / "infer_time.py", "--onnx", graph, "--poses", ctx.out["near_poses"],
                  "--calls", calls, "--warmup", warmup, "--out", out],
                 log=ctx.stage_dir / f"timing_seed{seed}.log", limits=limit(ctx, "infer_time"))
        rows.append({"seed": int(seed), **json.loads(out.read_text(encoding="utf-8"))})
    summary = {"device": "cpu", "calls": calls, "median_ms": float(np.median([r["median_ms"] for r in rows])),
               "p99_ms_worst_seed": float(max(r["p99_ms"] for r in rows)), "per_seed": rows}
    path = ctx.stage_dir / "inference_timing.json"
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    ctx.metrics["inference_cpu_median_ms"] = round(summary["median_ms"], 5)
    ctx.metrics["inference_cpu_p99_ms"] = round(summary["p99_ms_worst_seed"], 5)
    return {"inference": str(path)}


# -- 8. report -----------------------------------------------------------------------------------------------

FULL_TRAIN_DIRECTIONS = 820  # about 1000 lattice picks minus the six holes (the split report gives the real count)


def train_estimate(runs: Sequence[Mapping[str, Any]], *, batch_size: int, full_train_views: int, epochs: int,
                   seeds: int) -> Dict[str, Any]:
    """Seconds of the full run's training from a quick run's trainer records.

    Training time is steps x seconds per step: full steps = ceil(views / batch) x epochs x seeds (both arms come
    from one run of `epochs` epochs). The step time is the warm one (train_near_view.steady_step_seconds: every
    epoch but each seed's first). The start-up the first seed paid is added once. The earlier formula divided the
    first seed's whole time, start-up included, by its 3 short epochs and so scaled the start-up by the full
    run's size (118 min for a 15 min job)."""
    step = T.steady_step_seconds(runs, batch_size)
    steps = T.steps_per_epoch(full_train_views, batch_size) * int(epochs) * int(seeds)
    first = runs[0]
    first_steps = int(first.get("steps_per_epoch") or T.steps_per_epoch(first["train_views"], batch_size)) * int(first["epochs_run"])
    startup = max(0.0, float(first["seconds"]) - step["step_seconds"] * first_steps) if step["basis"] == "steady" else 0.0
    return {"seconds": step["step_seconds"] * steps + startup, "step_ms": step["step_seconds"] * 1000.0, "steps": steps,
            "startup_s": startup, "basis": step["basis"]}


def full_run_estimate(ctx: Any) -> Optional[Dict[str, Any]]:
    """From a quick run only: what its measured rates say about the full run of the gated mesh (minutes). Rays
    scale the collection and the scoring (rays x rays per view); steps (views / batch x epochs x seeds) scale the
    training, at the warm step time."""
    if ctx.mode != "quick":
        return None
    full, quick = CFG["split"]["full"], ctx.p
    full_views, full_rays, shells = 4000, 64, len(shell_list(ctx))
    ray_factor = (full_rays / float(quick["rays"])) ** 2
    collect = float(ctx.out.get("collect_seconds") or 0.0) * (full_views / float(quick["views"])) * ray_factor
    summary = json.loads(Path(ctx.out["train_summary"]).read_text(encoding="utf-8"))
    model_cfg = T.load_config(IDEA / CFG["train"]["config"])
    trained = train_estimate(summary["runs"], batch_size=int(model_cfg["data"]["batch_size"]),
                             full_train_views=FULL_TRAIN_DIRECTIONS * shells, epochs=int(model_cfg["optim"]["epochs"]),
                             seeds=int(GATE_CFG["seeds_required"]))
    train = trained["seconds"]
    rate = ctx.out["score_rate"]
    scored = 3 * int(full["max_scored_per_band"]) * shells  # an upper figure: three bands of 300 directions
    scores = scored * (8 + 2) + int(full["max_scored_per_band"]) * shells * 8
    score = float(rate["seconds_per_view"]) * ray_factor * scores
    total_min = (collect + train + score) / 60.0
    return {"collect_min": collect / 60.0, "train_min": train / 60.0, "score_min": score / 60.0, "total_min": total_min,
            "collect_known": bool(ctx.out.get("collect_seconds")),
            "train_step_ms": trained["step_ms"], "train_steps": trained["steps"], "train_basis": trained["basis"],
            "train_over_its_limit": train > float(CFG["limits_s"]["full"]["train"][0]),
            "over_limit": total_min > float(CFG["estimates_min"]["full_stop_and_ask_over_min"])}


def build_report(ctx: Any) -> Dict[str, Any]:
    """Every reported number and the gate rows, from arms.json. Decides nothing."""
    arms = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
    split = load_split(ctx)
    sc = split_cfg(ctx)
    scored = json.loads(Path(ctx.out["scored_views"]).read_text(encoding="utf-8"))
    seeds = list(ctx.p["seeds"])
    directions = int(split["directions"])
    names = list(split["band_names"])
    near = near_band_names(ctx, split)
    gated_arm = str(GATE_CFG["arm"])
    kw = dict(resamples=int(ctx.p["bootstrap_resamples"]), seed=int(GATE_CFG["bootstrap_seed"]),
              level=float(GATE_CFG["ci_level"]))
    per_band = {b: BS.measure_region(arms, scored["bands"][b], directions, seeds, model_arm=gated_arm, **kw) for b in names}
    near_m = BS.measure_region(arms, scored["near"], directions, seeds, model_arm=gated_arm, **kw)
    unit_dirs = np.load(ctx.out["unit_directions"])
    all_views = np.asarray(scored["all"], np.int64)
    cap_views = all_views[unit_dirs[all_views % directions, 1] > float(CFG["score"]["old_cap_min_y"])]
    cap_m = BS.measure_region(arms, cap_views.tolist(), directions, seeds, model_arm=gated_arm, **kw)
    fixed_m = None
    if all(f"{ARM_FIXED}_seed{s}" in arms for s in seeds):
        fixed_m = BS.measure_region(arms, scored["near"], directions, seeds, model_arm=ARM_FIXED, **kw)

    min_eta = float(GATE_CFG["min_eta"])
    max_upper = float(GATE_CFG["max_ratio_vs_sah_ci_upper"])
    rows = BS.gate_rows(near_m, seeds)
    uppers = [float(e) for e in sc["band_edges_deg"]] + [float(sc["hole_radius_deg"])]
    works = BS.works_up_to(names, uppers, per_band, seeds, min_eta=min_eta, max_ci_upper=max_upper,
                           min_directions=int(sc["min_band_directions"]))
    lookup = BS.lookup_note(near_m, seeds)
    summary = json.loads(Path(ctx.out["train_summary"]).read_text(encoding="utf-8"))
    timing = json.loads(Path(ctx.out["inference"]).read_text(encoding="utf-8"))
    headroom = json.loads(Path(ctx.out["headroom"]).read_text(encoding="utf-8"))

    for row in rows:
        seed = row["unit"].split()[-1]
        ctx.metrics[f"near_eta_seed{seed}"] = round(float(row["eta"]), 4)
        ctx.metrics[f"near_model_vs_fixed_plane_ci_upper_seed{seed}"] = round(float(row["ratio_vs_constant_ci_upper"]), 5)
        ctx.metrics[f"near_model_vs_sah_ci_upper_seed{seed}"] = round(float(row["ratio_vs_sah_ci_upper"]), 5)
    if not near_m.get("empty"):
        ctx.metrics["near_oracle_vs_sah"] = round(near_m["oracle_vs_sah"][0], 5)
        ctx.metrics["near_fixed_plane_vs_sah"] = round(near_m["constant_vs_sah"][0], 5)
        if "lookup" in near_m:
            ctx.metrics["near_lookup_vs_sah"] = round(near_m["lookup"]["vs_sah"][0], 5)
    if works["limit_deg"] is not None:
        ctx.metrics["works_up_to_deg"] = float(works["limit_deg"])

    lines: List[str] = []
    if lookup["table_is_enough"]:
        lines += [lookup["line"], ""]
    lines += [f"# {ctx.idea.name} - gate summary ({ctx.mode} run, mesh {ctx.p['mesh']})", "",
              f"dataset: `{ctx.out['dataset']}`  ",
              f"seeds: {seeds}; resamples: {ctx.p['bootstrap_resamples']}; gated arm: the smoothed early stop  ",
              f"near views: test directions closer than {near_max_deg(ctx):g} degrees to the nearest trained direction "
              f"(bands {', '.join(near)}, pooled); training directions are {split['train_spacing_deg']:.2f} degrees apart  ",
              "VERDICT_LINE", "",
              f"**The model {works['sentence']}.** ({'; '.join(works['notes'])})", ""]
    if not lookup["table_is_enough"] and lookup["line"]:
        lines += [lookup["line"], ""]
    lines += ["## Gated: the near views", "",
              f"{near_m.get('views', 0)} views over {near_m.get('directions', 0)} directions. "
              + ("" if near_m.get("empty") else
                 f"Oracle / SAH {BS.ci_text(near_m['oracle_vs_sah'])}. Best fixed plane / SAH {BS.ci_text(near_m['constant_vs_sah'])}. "
                 + (f"Nearest-trained-view lookup / SAH {BS.ci_text(near_m['lookup']['vs_sah'])}." if "lookup" in near_m else "")), "",
              f"| seed | eta (>= {min_eta:g}) | model / best fixed plane [95 % range] (upper end < {max_upper:g}) | "
              f"model / SAH [95 % range] (upper end < {max_upper:g}) | model / lookup [95 % range] | rejected picks | passes |",
              "|---:|---:|---:|---:|---:|---:|---|"]
    for seed, row in zip(seeds, rows):
        got = near_m["seeds"].get(str(seed)) if not near_m.get("empty") else None
        ok = BS.row_passes(row, min_eta=min_eta, max_ci_upper=max_upper)
        if got is None:
            lines.append(f"| {seed} | n/a | n/a | n/a | n/a | n/a | no |")
        else:
            lines.append(f"| {seed} | {BS.ci_text(got['eta'], 3)} | {BS.ci_text(got['vs_constant'])} | {BS.ci_text(got['vs_sah'])} | "
                         f"{BS.ci_text(got['vs_lookup']) if 'vs_lookup' in got else 'n/a'} | {got['rejected_picks']} | "
                         f"{'yes' if ok else 'no'} |")
    lines += ["", "## Reported, not gated: every band", "",
              "Bands are the angle to the nearest trained direction. A band with no test direction, or with few, says "
              "so (see the split report).", "", *BS.band_table(names, per_band, seeds), ""]
    lines += ["## Reported, not gated: the old cap (test directions with y > "
              f"{CFG['score']['old_cap_min_y']:g})", "",
              "In idea 22 the whole cap was held out; here it holds training directions too, so this is a region "
              "report and not idea 22's test.", "",
              *BS.band_table(["old cap"], {"old cap": cap_m}, seeds), ""]
    if fixed_m is not None and not fixed_m.get("empty"):
        lines += ["## Reported, not gated: fixed epochs with no selection (near views)", "",
                  "| seed | eta | model / best fixed plane [95 % range] | model / SAH [95 % range] |", "|---:|---:|---:|---:|"]
        lines += [f"| {s} | {BS.ci_text(fixed_m['seeds'][str(s)]['eta'], 3)} | {BS.ci_text(fixed_m['seeds'][str(s)]['vs_constant'])} | "
                  f"{BS.ci_text(fixed_m['seeds'][str(s)]['vs_sah'])} |" for s in seeds]
        lines.append("")
    rule = summary["rule"]
    lines += ["## Training (GPU) and inference (processor)", "",
              f"Device: {summary['device']['device']} ({summary['device'].get('device_name')}), {summary['device'].get('torch_build')}. "
              f"Early stop: at least {rule['min_epochs']} epochs, mean of the last {rule['window']} validation values, "
              f"patience {rule['patience']}, at most {rule['max_epochs']} epochs.", "",
              "| seed | kept epoch | early stop reached at epoch | epochs run | seconds | weights |", "|---:|---:|---:|---:|---:|---:|"]
    lines += [f"| {r['seed']} | {r['stop']['best_epoch']} | {r['stop']['stop_epoch']} | {r['epochs_run']} | {r['seconds']:.1f} | "
              f"{r['parameters']} |" for r in summary["runs"]]
    lines += ["", f"Inference on the processor (ONNX Runtime, one thread, one view per call, {timing['calls']} calls per seed): "
                  f"median {timing['median_ms']:.4f} ms, 99th percentile {timing['p99_ms_worst_seed']:.4f} ms (worst seed). "
                  "The time includes the Python call. No speed claim is made here; a later timing idea must add this time.", ""]
    near_room = headroom.get("near", {})
    if near_room.get("views"):
        lines += [f"Headroom on all near test directions (label grid): the oracle is {near_room['oracle_gain_vs_fixed_plane_pct']:.2f} % "
                  f"below the best fixed plane and {near_room['oracle_gain_vs_sah_pct']:.2f} % below SAH.", ""]
    estimate = full_run_estimate(ctx)
    if estimate is not None:
        lines += ["## Full-run estimate from this quick run (gated mesh)", "",
                  f"Collection about {estimate['collect_min']:.0f} min"
                  + ("" if estimate["collect_known"] else " (not measured: the dataset was reused)")
                  + f", training about {estimate['train_min']:.0f} min"
                  + (" (an upper figure: no per-epoch times, start-up is inside)" if estimate["train_basis"] != "steady" else "")
                  + f", scoring about {estimate['score_min']:.0f} min: "
                  f"about {estimate['total_min']:.0f} min in all (plan: about {CFG['estimates_min']['full_high_depth_complexity']} min). "
                  f"Training: {estimate['train_steps']} steps at {estimate['train_step_ms']:.1f} ms a step. "
                  "Scaled by rays, views, steps and seeds; a rough figure.",
                  ("**Training would pass its time limit "
                   f"({CFG['limits_s']['full']['train'][0] / 60.0:.0f} min): check before the full run.**"
                   if estimate["train_over_its_limit"] else ""),
                  ("**Over 6 hours: stop and ask the owner before the full run.**" if estimate["over_limit"] else ""), ""]
        (ctx.stage_dir / "full_run_estimate.json").write_text(json.dumps(estimate, indent=2), encoding="utf-8")
    lines += ["## What this does not show", "",
              "A range covers which directions were sampled, on one mesh, fixed rays and one trained model per seed. Cost is "
              "the frozen Ct * box + Ci * tri count, not wall time. A rejected pick costs the SAH tree's. Nothing is culled, "
              "so wrongly hidden parts do not apply; if a later step culls, they are reported only.", ""]
    return {"lines": lines, "rows": rows, "near": near_m, "per_band": per_band, "fixed": fixed_m, "works": works,
            "lookup": lookup, "seeds": seeds}


def write_reported_arms(ctx: Any, report: Mapping[str, Any], evidence: str) -> Optional[Path]:
    """reported_arms.json (schema 1 of tools/runq/reported_arms.py) at the run folder: the gated arm against every
    other arm on the gate's views, as pooled cost ratios per seed. Skipped when a ratio is not a positive number."""
    near, seeds, fixed = report["near"], report["seeds"], report["fixed"]
    if near.get("empty"):
        return None
    def tiers(fn) -> Dict[str, float]:
        return {f"seed {s}": float(fn(str(s))) for s in seeds}
    model_vs_sah = {str(s): near["seeds"][str(s)]["vs_sah"][0] for s in seeds}
    arms = [{"name": "best fixed plane", "real_method": True, "winner": None,
             "ratio_vs_gated": tiers(lambda s: 1.0 / near["seeds"][s]["vs_constant"][0])},
            {"name": "oracle (measured best cell per view)", "real_method": False, "winner": None,
             "ratio_vs_gated": tiers(lambda s: near["oracle_vs_sah"][0] / model_vs_sah[s])}]
    if "lookup" in near:
        arms.append({"name": "nearest-trained-view lookup", "real_method": True, "winner": None,
                     "ratio_vs_gated": tiers(lambda s: 1.0 / near["seeds"][s]["vs_lookup"][0])})
    if fixed is not None and not fixed.get("empty"):
        arms.append({"name": "network, fixed epochs with no selection", "real_method": True, "winner": None,
                     "ratio_vs_gated": tiers(lambda s: fixed["seeds"][s]["vs_sah"][0] / model_vs_sah[s])})
    values = [v for arm in arms for v in arm["ratio_vs_gated"].values()]
    if not all(np.isfinite(v) and v > 0 for v in values):
        return None
    path = Path(ctx.root) / "reported_arms.json"
    path.write_text(json.dumps({"schema": 1, "gated": "network, smoothed early stop", "written_by": "flow",
                                "evidence": evidence, "arms": arms}, indent=2) + "\n", encoding="utf-8")
    return path
