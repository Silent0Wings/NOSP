"""Idea 157 -- grid classifier with OFFSET BINS (plan: .ignore/implementation/plan_grid_classifier_offset_bins.md).

Idea 130 with one change: the per-normal sigmoid offset head (SmoothL1, never snapped to a measured offset) is
replaced by 21 x 25 offset-bin logits. Arm offset_bins (gated): argmax normal, then the argmax of that normal's 25
bin logits; t is the bin's grid offset, always a measured candidate. Reported arms: grid_21x25 (one joint softmax,
as in idea 130), constant_most_common (the ablation), and idea 130's finished run (read, not re-run).

Where a network runs: training on the GPU (playground/_shared/gpu_train.py). The run-time decision is a native CPU
call (cpp/nosp_x157_infer): its answer feeds the CPU BVH builder, it is cheap and it is not live; see
configs/offset_bins.json `cpu_network_work`. Feature building and the network are both inside the gated time.

  source            pins (idea 16's oriented_bunny.py), the evaluator pin, the latency tool pin; INCOMPLETE while empty
  dataset           S.datagen free_oriented (shared cache, idea 16's parameters)
  pca_dataset       the same views with --families pca (for the PCA baseline)
  split             F.splits_for (interleaved): train / val / test
  geometry_features bunny descriptors, then the 30-d view features of every view (idea 16's encoder)
  estimate          network rows, seconds per stage and the full-run minutes, scaled from a measured rate
  train_bins        offset_bins and grid_21x25 on the measured labels, on the GPU, once per seed (full: 3 seeds)
  export_onnx       ONNX per run + provenance; the native weights file and its sha256 per seed
  guard             network-must-decide on the VALIDATION views, per run (reported only)
  latency           native decision per view, per seed: features and network timed apart, AVX2 and the scalar fallback, A/A
  predict           test views: the ONNX of each run -> CSV v1; the most-common-class ablation -> CSV v1
  eval              nosp_pred_eval for every run and for the PCA best-offset planes
  eval_baselines    AA-SAH, PCA, exhaustive (oracle), each run, the 95 % range of each ratio, idea 130's reference; breakdown.json
  verdict           GateSpec on offset_bins: the worst seed decides (every seed must pass)

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""

from __future__ import annotations

import dataclasses
import functools
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, IDEA.parents[1] / "tools" / "training"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import family_root as F  # noqa: E402
import flow_common as fc  # noqa: E402
import native_infer as NI  # noqa: E402  (this idea's weights file, tool I/O, latency statistics, checks)
import offset_bins_core as G  # noqa: E402  (this idea's network, decode, guard, cost summaries)
import stages as S  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402
from cpu_network_rule import cpu_network_guard, require_declared_cpu_inference, refuse_cpu_training_env  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "offset_bins.json").read_text(encoding="utf-8"))
BUNNY = fc.REPO / "external" / "3d" / "bunny.obj.txt"
FAM = F.FREE_ORIENTED
REQUIRED_ETA = float(CFG["required_eta"])
K = int(CFG["offset_count"])
ARMS = (G.ARM_BINS, G.ARM_JOINT)


def _load_oriented_bunny():
    """Idea 16's oriented_bunny.py, loaded by path under a private name (nothing of idea 16 is edited)."""
    name = "idea16_oriented_bunny"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / CFG["oriented_bunny"])
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load {CFG['oriented_bunny']}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


OB = _load_oriented_bunny()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE) and must match the file as it stands."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/offset_bins.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def _tool_check(rel: str, want: str, key: str, how: str) -> None:
    path = fc.REPO / rel
    if not path.is_file():
        raise Incomplete(f"{rel} is not built ({how})")
    if not want:
        raise Incomplete(f"configs/offset_bins.json {key} is empty; pin {rel} ({fc.sha256_file(path)})")
    if fc.sha256_file(path) != want:
        raise fc.StepFailed(f"{rel} is {fc.sha256_file(path)}, pinned {want}")


def guarded(fn):
    """A stage body: bad input files and shapes end the run as ERROR (StepFailed), not as a crash."""
    @functools.wraps(fn)
    def inner(ctx: Context):
        try:
            return fn(ctx)
        except (fc.StepFailed, Incomplete):
            raise
        except (ValueError, OSError, KeyError, TypeError, RuntimeError, ImportError) as exc:
            raise fc.StepFailed(f"{type(exc).__name__}: {exc}") from exc
    return inner


def _out(ctx: Context) -> Path:
    folder = ctx.stage_dir
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _rel(ctx: Context, path: Any) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def _labels(ctx: Context, key: str = "dataset", fam=FAM) -> F.Labels:
    try:
        return F.load_labels(Path(ctx.out[key]), fam)
    except F.LabelError as exc:
        raise Incomplete(f"no family-{fam.id} labels: {exc}")


def _split(ctx: Context) -> Dict[str, List[int]]:
    return json.loads((ctx.root / ctx.out["split_indices"]).read_text(encoding="utf-8"))


def _offsets() -> List[float]:
    """The K grid offsets in the collector's float32 arithmetic: a decoded t is exactly a measured candidate."""
    return [F.candidate_t(k, K) for k in range(K)]


def _scene(ctx: Context):
    """(provenance, camera target, bunny geometry descriptors). The mesh must be the one the dataset was made
    from: same sha256 and the same AABB."""
    import view_parameter_predictor as vpp
    prov = json.loads(Path(ctx.out["dataset"] + ".provenance.json").read_text(encoding="utf-8"))
    if not BUNNY.is_file():
        raise Incomplete(f"{BUNNY} missing; cannot compute the bunny geometry descriptors")
    if fc.sha256_file(BUNNY) != prov.get("mesh_sha256"):
        raise fc.StepFailed(f"{BUNNY.name} differs from the mesh the dataset was generated from "
                            f"(mesh_sha256 {prov.get('mesh_sha256')})")
    verts = OB.load_obj_vertices(BUNNY)
    lo = np.array([prov[f"aabb_min_{a}"] for a in "xyz"])
    hi = np.array([prov[f"aabb_max_{a}"] for a in "xyz"])
    if not (np.allclose(verts.min(axis=0), lo, atol=1e-5) and np.allclose(verts.max(axis=0), hi, atol=1e-5)):
        raise fc.StepFailed("bunny vertex AABB differs from the dataset provenance AABB")
    return prov, OB.aabb_center(prov), vpp.compute_geometry_descriptors(verts)


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _score(ctx: Context, exe: Path, labels: Path, predictions: Path, prefix: Path, name: str) -> str:
    """nosp_pred_eval on one predictions CSV; returns the views CSV path (relative to ctx.root)."""
    folder = _out(ctx)
    proc = fc.run([exe, "--labels", labels, "--predictions", predictions, "--out", prefix,
                   "--required-eta", str(REQUIRED_ETA), "--split-name", name],
                  log=folder / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    return _rel(ctx, Path(str(prefix) + "_views.csv"))


def _pred_classes(path: Path) -> Dict[int, int]:
    """A predictions CSV v1 (mode root: viewId, family, normal, t, 0, 0) -> {view: normal}."""
    out: Dict[int, int] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or not line[0].isdigit():
            continue
        parts = line.split(",")
        out[int(parts[0])] = int(parts[2])
    return out


# ---------------------------------------------------------------------------
# stages
# ---------------------------------------------------------------------------

def stage_source(ctx: Context) -> Dict[str, Any]:
    """Pins of the reused files, the evaluator and the latency tool; the declared limits. Nothing is computed."""
    _pin_check(dict(CFG["pins"]))
    _tool_check(CFG["tool"], CFG["tool_sha256"], "tool_sha256", "owner: measured-prediction-evaluator")
    lat = CFG["latency"]
    _tool_check(lat["tool"], lat["tool_sha256"], "latency.tool_sha256",
                "playground/157_grid_classifier_offset_bins/cpp/build_tool.bat")
    try:
        backends = NI.parse_backends(lat["backends"])
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc
    if lat["gated_backend"] not in backends:
        raise fc.StepFailed(f"latency.gated_backend {lat['gated_backend']!r} is not in latency.backends")
    if float(lat["declared_p99_limit_us"]) != G.LATENCY_P99_LIMIT_US:
        raise fc.StepFailed(f"latency.declared_p99_limit_us {lat['declared_p99_limit_us']} differs from the gate's "
                            f"{G.LATENCY_P99_LIMIT_US} (offset_bins_core.LATENCY_P99_LIMIT_US)")
    if CFG["gate"] != G.GATE:
        raise fc.StepFailed("the config's gate text differs from offset_bins_core.GATE")
    if not CFG.get("cpu_network_work"):
        raise fc.StepFailed("configs/offset_bins.json must declare cpu_network_work (where a network runs on the CPU)")
    return {"tool": CFG["tool"], "latency_tool": lat["tool"], "pins_checked": len(CFG["pins"]) + 2,
            "cpu_network_work": CFG["cpu_network_work"]}


def stage_pca_dataset() -> Stage:
    """The same views collected with --families pca (shared cache); used only by the PCA baseline."""
    inner = S.datagen("pca_dataset", families="pca")

    def fn(ctx: Context):
        saved, ctx.dataset_override = ctx.dataset_override, None
        try:
            out = inner.fn(ctx)
        finally:
            ctx.dataset_override = saved
        return {"dataset_pca": out["dataset"]}
    return Stage("pca_dataset", fn, "same bunny views with the PCA family (for the PCA baseline)")


@guarded
def stage_split(ctx: Context) -> Dict[str, Any]:
    lab = _labels(ctx)
    split = F.splits_for(lab, ctx.p["split"])
    sizes = G.split_check(split)
    path = _out(ctx) / "split_indices.json"
    path.write_text(json.dumps(split), encoding="utf-8")
    return {"split_indices": _rel(ctx, path), "sizes": sizes}


@guarded
def stage_geometry_features(ctx: Context) -> Dict[str, Any]:
    """Bunny descriptors, then the 30-d features of every view (idea 16's vpp.encode_features)."""
    _, target, geom = _scene(ctx)
    lab = _labels(ctx)
    feats = OB.view_features(lab.records, target, geom).astype(np.float32)
    folder = _out(ctx)
    desc = folder / "geometry_descriptors.json"
    desc.write_text(json.dumps({**geom.to_dict(), "camera_target": target.tolist()}, indent=2), encoding="utf-8")
    feat_path = folder / "features.npy"
    np.save(feat_path, feats)
    ctx.metrics["pca_lambda_max"] = round(geom.lambda_max, 6)
    return {"features": _rel(ctx, feat_path), "geometry_file": _rel(ctx, desc),
            "feature_dim": int(feats.shape[1]), "views": int(feats.shape[0])}


@guarded
def stage_estimate(ctx: Context) -> Dict[str, Any]:
    """Network rows and seconds per network stage, before any of them runs (PLAYGROUND_RULES section 14).
    The rate (seconds per network row) is MEASURED: this idea's own quick run when it exists, else idea 130's
    recorded full run of the same body on the same GPU path. With no measured rate the estimate is `unknown`,
    never a guess. A stage estimated above estimate.max_stage_seconds stops the run here."""
    sizes = ctx.out["sizes"]
    est = CFG["estimate"]
    seeds = [int(s) for s in ctx.p["seeds"]]
    nseeds = len(seeds)
    fixed = float(est["fixed_train_seconds"])
    rows = G.estimate_rows(int(sizes["train"]), int(sizes["val"]), int(sizes["test"]), int(ctx.p["epochs"]),
                           arms=len(ARMS), smooth=float(CFG["network"]["lambda_smooth"]) > 0.0, seeds=nseeds)
    # The rate is MEASURED by the kept one-seed full run (its arm summaries: train seconds over network rows, on this
    # GPU). The quick run is start-up dominated (about 10 times too slow per row), so it is only a fallback.
    rate, source = None, "no measured rate yet (keep the one-seed full run, or run --quick first)"
    kept_dir = fc.REPO / est["one_seed_full_run_dir"] / "07_train_bins"
    kept = [s for s in (_read_json(p) for p in sorted(kept_dir.glob("*_train_summary.json"))) if s] if kept_dir.is_dir() else []
    rate = G.measured_row_rate(kept)
    if rate is not None:
        source = (f"the kept one-seed full run ({sum(int(s['network_rows']) for s in kept)} rows in "
                  f"{sum(float(s['train_seconds']) for s in kept):.1f} s, measured on this machine)")
    quick_root = fc.output_root(ctx.idea, "quick")
    own = sorted(quick_root.glob(f"*_train_bins/{G.ARM_BINS}_s*_train_summary.json"))
    summary = _read_json(own[0]) if own and rate is None else None
    if summary and summary.get("seconds_per_network_row"):
        rate = float(summary["seconds_per_network_row"])
        source = (f"this idea's quick run ({summary.get('network_rows')} rows in {summary.get('train_seconds')} s on "
                  f"{summary.get('device_name')}; start-up dominated, so an upper estimate)")
    elif rate is None:
        parent = _read_json(fc.REPO / CFG["reference"]["parent_train_summary"])
        if parent and parent.get("train_seconds") and parent.get("train_views"):
            parent_rows = int(parent["epochs"]) * (2 * int(parent["train_views"]) + int(parent["val_views"]))
            rate = float(parent["train_seconds"]) / parent_rows
            source = (f"idea 130's full run ({parent_rows} rows in {parent['train_seconds']} s on "
                      f"{parent.get('device_name')}; same body, smaller heads)")
    seconds = G.estimate_seconds(rows, rate, fixed)
    # One seed = one training run of both arms: its own estimate is what max_stage_seconds limits.
    per_seed_train = G.estimate_seconds({"train_bins": rows["train_bins"] // nseeds}, rate, fixed)["train_bins"]

    # Full-run minutes: the one-seed full run that was kept (state.json, stage seconds, measured on this machine)
    # gives the fixed overhead and the latency + scoring time of one seed; the training of every seed comes from
    # the quick-run rate above. The scoring is counted per seed, so this is an upper estimate.
    recorded = _recorded_one_seed(est)
    minutes = None
    if recorded and per_seed_train is not None:
        per_seed_other = recorded.get("latency", 0.0) + recorded.get("eval", 0.0) + recorded.get("eval_baselines", 0.0)
        overhead = sum(recorded.values()) - recorded.get("train_bins", 0.0) - per_seed_other
        minutes = (overhead + nseeds * (per_seed_train + per_seed_other)) / 60.0
    report = {"mode": ctx.mode, "sizes": sizes, "epochs": int(ctx.p["epochs"]), "arms": list(ARMS), "seeds": seeds,
              "network_rows": rows, "seconds_per_network_row": rate, "rate_source": source,
              "estimated_seconds": seconds, "estimated_seconds_per_seed_train": per_seed_train,
              "max_stage_seconds": float(est["max_stage_seconds"]),
              "one_seed_recorded_stage_seconds": recorded,
              "full_run_minutes_estimate": None if minutes is None else round(minutes, 1),
              "max_full_run_minutes": float(est["max_full_run_minutes"]),
              "device": {"train_bins": "GPU (gpu_train.resolve_device)", "export_onnx": "CPU (ONNX Runtime, one batch)",
                         "guard": "CPU (ONNX Runtime, one batch)", "predict": "CPU (ONNX Runtime, one batch)",
                         "latency": "CPU (native tool; timed calls, not counted here)"},
              "latency_calls": int(CFG["latency"]["iters"]) * (len(CFG["latency"]["backends"]) + 2) * nseeds}
    path = _out(ctx) / "estimate.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, n in rows.items():
        s = seconds[name]
        print(f"  estimate: {name}: {n} network rows, " + ("unknown seconds" if s is None else f"about {s:.1f} s"))
    print(f"  estimate: rate from {source}")
    if minutes is None:
        print("  estimate: FULL-RUN MINUTES UNKNOWN: needs the quick-run rate and the kept one-seed full run "
              f"({CFG['estimate']['one_seed_full_run_dir']})")
    else:
        print(f"  estimate: FULL RUN, {nseeds} seed(s): about {minutes:.1f} min "
              f"(one seed: {sum(recorded.values()) / 60.0:.1f} min recorded)")
        if minutes > float(est["max_full_run_minutes"]):
            print(f"  estimate: !!! OVER {est['max_full_run_minutes'] / 60:.0f} HOURS: {minutes / 60:.2f} h, "
                  "the full run is NOT started")
    # Caps: the per-stage limit is per seed for train_bins (one training run of both arms); the total limit covers the
    # whole train_bins stage. The other stages are one call each: their total is checked against the per-stage limit.
    problems = G.train_cap_problems(per_seed_train, seconds["train_bins"], nseeds=nseeds,
                                    per_seed_limit_s=float(est["max_stage_seconds"]),
                                    total_limit_s=float(est["max_train_total_seconds"]))
    problems += [f"{k} ({v:.0f} s)" for k, v in seconds.items()
                 if k != "train_bins" and v is not None and v > float(est["max_stage_seconds"])]
    if problems:
        raise fc.StepFailed("estimate over a stage limit: " + "; ".join(problems)
                            + "; fix the stage before the run")
    if ctx.mode == "full":
        if minutes is None:
            raise fc.StepFailed("the full-run estimate needs a measured rate (run --quick first) and the kept one-seed "
                                f"full run ({est['one_seed_full_run_dir']}); no full run without it")
        if minutes > float(est["max_full_run_minutes"]):
            raise fc.StepFailed(f"full run estimated at {minutes / 60:.2f} h, over the "
                                f"{est['max_full_run_minutes'] / 60:.0f} h limit (owner: longer runs wait)")
    for name, n in rows.items():
        ctx.metrics[f"estimate_rows_{name}"] = float(n)
    if seconds["train_bins"] is not None:
        ctx.metrics["estimate_seconds_train_bins"] = round(float(seconds["train_bins"]), 2)
    if minutes is not None:
        ctx.metrics["estimate_full_run_minutes"] = round(minutes, 1)
    return {"estimate": _rel(ctx, path), "estimate_report": report}


def _recorded_one_seed(est: Dict[str, Any]) -> Optional[Dict[str, float]]:
    """Stage seconds of the kept one-seed full run (state.json). None when it is not on disk."""
    state = _read_json(fc.REPO / est["one_seed_full_run_dir"] / "state.json")
    if not state or not isinstance(state.get("stages"), dict):
        return None
    return {name: float((rec or {}).get("seconds") or 0.0) for name, rec in state["stages"].items()}


@guarded
def stage_train_bins(ctx: Context) -> Dict[str, Any]:
    """Both networks on the measured labels of the training views, on the GPU (gpu_train.resolve_device: CUDA or
    a loud error). The bin head's targets are every normal's cheapest measured bin; the regret terms read the
    measured costs (per normal for the class head, all 21 x 25 for the bin head and the joint arm)."""
    try:
        import torch
    except ImportError:
        raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
    import gpu_train as GT
    try:
        device = GT.resolve_device(str(CFG["train"]["device"]))
    except RuntimeError as exc:
        raise Incomplete(f"BLOCKED: train_bins: no CUDA; CPU network work is not allowed (owner rule 2026-11-18): "
                         f"{exc}") from exc
    cpu_network_guard(device, "train_bins")  # CUDA, no CPU fallback
    lab = _labels(ctx)
    split = _split(ctx)
    feats = np.load(ctx.root / ctx.out["features"])
    if lab.offset_count != K:
        raise fc.StepFailed(f"labels have {lab.offset_count} offsets, config says {K}")
    N = len(lab.records)
    sah = np.asarray(lab.records["sahCost"], dtype=np.float64)
    valid = np.flatnonzero(lab.valid)
    reg_normal = np.zeros((N, G.NORMALS))
    reg_normal[valid] = G.regret_matrix(G.per_normal_costs(lab.costs[valid], K), sah[valid])
    reg_joint = np.zeros((N, G.NORMALS * K))
    reg_joint[valid] = G.regret_matrix(lab.costs[valid], sah[valid])
    bin_target = np.zeros((N, G.NORMALS), dtype=np.int64)
    bin_target[valid] = G.best_bins(lab.costs[valid], K)
    weight = G.view_weights(sah, split["train"])
    # View smoothness (the gate's "view-smoothness regularized"): idea 16's nearest same-shell train view.
    from dataset_preprocessor import compute_norm_stats, compute_radii, compute_unit_directions, detect_shells
    stats = compute_norm_stats(lab.records)
    shell = detect_shells(compute_radii(lab.records, stats))
    dirs = compute_unit_directions(lab.records, stats)
    train_idx = np.asarray(split["train"], dtype=np.int64)
    pair_of = np.arange(N, dtype=np.int64)
    pair_of[train_idx] = OB.neighbour_pairs(dirs, shell, train_idx)
    net = CFG["network"]
    folder = _out(ctx)
    seeds = [int(s) for s in ctx.p["seeds"]]
    runs: Dict[str, Dict[str, Any]] = {}
    # Classes of views outside the split are never indexed; the clip only keeps the tensors valid.
    targets = {G.ARM_BINS: (np.clip(lab.normal, 0, G.NORMALS - 1), reg_normal),
               G.ARM_JOINT: (np.clip(lab.best_index, 0, G.NORMALS * K - 1), reg_joint)}
    for seed in seeds:
        for arm in ARMS:
            tag = G.run_tag(arm, seed)
            cls_target, reg_cls = targets[arm]
            model, summary = G.train_offset_bins_net(
                arm, feats, cls_target, bin_target if arm == G.ARM_BINS else None, reg_cls, reg_joint, weight,
                split["train"], split["val"], pair_of, offset_count=K, seed=seed, epochs=int(ctx.p["epochs"]),
                hidden=int(net["hidden"]), batch=int(net["batch"]), lr=float(net["learning_rate"]),
                lambda_cost=float(net["lambda_cost"]), lambda_smooth=float(net["lambda_smooth"]),
                lambda_bin_ce=float(net["lambda_bin_ce"]), lambda_bin_regret=float(net["lambda_bin_regret"]),
                bin_label_smoothing=float(net["bin_label_smoothing"]), device=device)
            ckpt = folder / f"{tag}_model.pt"
            torch.save({k: v.detach().cpu() for k, v in model.state_dict().items()}, ckpt)
            (folder / f"{tag}_train_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
            runs[tag] = {"arm": arm, "seed": seed, "checkpoint": _rel(ctx, ckpt),
                         "summary": {k: v for k, v in summary.items() if k != "history"}}
            ctx.metrics[f"val_top1_{tag}"] = round(float(summary["val_top1"]), 4)
            ctx.metrics[f"val_decoded_regret_{tag}"] = round(float(summary["best_val_decoded_regret"]), 6)
            ctx.metrics[f"train_seconds_{tag}"] = float(summary["train_seconds"])
            ctx.metrics[f"train_network_rows_{tag}"] = float(summary["network_rows"])
    training = {k: device[k] for k in ("device", "device_name", "torch_build", "cpu_fallback", "device_reason")}
    training["precision"] = "fp32 (TF32 off)"
    ctx.metrics["train_cpu_fallback"] = 1.0 if device["cpu_fallback"] else 0.0
    print(f"  training: {len(seeds)} seed(s) {seeds}, {training['device']} ({training['device_name']}), "
          f"{training['torch_build']}, {training['precision']}")
    return {"runs": runs, "seeds": seeds, "training": training}


@guarded
def stage_export_onnx(ctx: Context) -> Dict[str, Any]:
    """ONNX under _output only, stamped with the dataset provenance; the native weights file (X157MLP1) of the
    gated arm, checked against the ONNX on the validation views in one batched call, and its sha256."""
    require_declared_cpu_inference("export_onnx", "the ONNX export check (ONNX Runtime, CPU)")  # declared in cpu_network_work (owner item 125)
    import predict_onnx as po
    import torch
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    feats = np.load(ctx.root / ctx.out["features"])
    feats_dim = int(feats.shape[1])
    net = CFG["network"]
    lat = CFG["latency"]
    folder = _out(ctx)
    onnx_rel: Dict[str, str] = {}
    weights_rel: Dict[str, str] = {}      # seed -> the native weights file of that seed's bins arm
    weights_sha: Dict[str, str] = {}      # seed -> its sha256
    pins = lat["weights_sha256"] or {}    # null = not pinned; else {"<seed>": "<sha256>"}
    val = np.asarray(_split(ctx)["val"], dtype=np.int64)
    diffs: List[float] = []
    for tag, run in ctx.out["runs"].items():
        arm, seed = run["arm"], int(run["seed"])
        ckpt = ctx.root / run["checkpoint"]
        model = G.build_net(arm, in_dim=feats_dim, hidden=int(net["hidden"]), offset_count=K)
        model.load_state_dict(torch.load(ckpt, map_location="cpu"))
        path = folder / f"{tag}.onnx"
        G.export_onnx(model, arm, feats_dim, path)
        stamp_onnx(path, provenance_for_dataset(Path(ctx.out["dataset"]), ckpt))
        onnx_rel[tag] = _rel(ctx, path)
        ctx.metrics[f"onnx_size_bytes_{tag}"] = path.stat().st_size
        if arm == G.ARM_BINS:
            wpath = folder / f"{tag}.x157w"
            dims = NI.write_weights({k: v.numpy() for k, v in model.state_dict().items()}, wpath, bins=K,
                                    t_lo=G.T_LO, t_hi=G.T_HI)
            sha = dims["sha256"]
            if pins.get(str(seed)) and pins[str(seed)] != sha:
                raise fc.StepFailed(f"{wpath.name} is {sha}, configs/offset_bins.json latency.weights_sha256 "
                                    f"says {pins[str(seed)]}")
            outputs = po.run_onnx(path, {G.INPUT_NAME: feats[val]})
            logits, bins = NI.mlp_forward(NI.read_weights(wpath, sha), feats[val])
            diff = max(NI.max_abs_diff(logits, outputs["class_logits"]), NI.max_abs_diff(bins, outputs["bin_logits"]))
            ctx.metrics[f"weights_file_vs_onnx_max_abs_{tag}"] = diff
            diffs.append(diff)
            if diff > float(lat["check_tol"]):
                raise fc.StepFailed(f"{wpath.name} differs from {path.name} by {diff:.3g} on the validation views "
                                    f"(tolerance {lat['check_tol']})")
            (folder / f"{tag}.x157w.sha256").write_text(sha + "\n", encoding="utf-8")
            weights_rel[str(seed)] = _rel(ctx, wpath)
            weights_sha[str(seed)] = sha
    if set(weights_rel) != {str(int(s)) for s in ctx.p["seeds"]}:
        raise fc.StepFailed(f"no {G.ARM_BINS} checkpoint for every seed; nothing for the native tool")
    ctx.metrics["weights_file_vs_onnx_max_abs"] = max(diffs)
    return {"onnx": onnx_rel, "mlp_weights": weights_rel, "mlp_weights_sha256": weights_sha}


@guarded
def stage_guard(ctx: Context) -> Dict[str, Any]:
    """Network-must-decide on the VALIDATION views. REPORTED ONLY (owner 2026-11-15): one normal can be the best
    answer from every view; the always-most-common-class ablation decides whether a PASS is earned."""
    require_declared_cpu_inference("guard", "the network-must-decide check (ONNX Runtime, CPU)")  # declared in cpu_network_work (owner item 125)
    import predict_onnx as po
    lab = _labels(ctx)
    split = _split(ctx)
    feats = np.load(ctx.root / ctx.out["features"])
    val = np.asarray(split["val"], dtype=np.int64)
    train = np.asarray(split["train"], dtype=np.int64)
    report: Dict[str, Any] = {}
    problems: List[str] = []
    for tag, run in ctx.out["runs"].items():
        arm = run["arm"]
        outputs = po.run_onnx(ctx.root / ctx.out["onnx"][tag], {G.INPUT_NAME: feats[val]})
        if arm == G.ARM_BINS:
            pred, truth_all, classes = np.argmax(outputs["class_logits"], axis=1), lab.normal, G.NORMALS
        else:
            pred, truth_all, classes = np.argmax(outputs["joint_logits"], axis=1), lab.best_index, G.NORMALS * K
        most = G.most_common_class(truth_all[train], classes)
        reasons = G.network_problems(pred, truth_all[val], most, classes=classes,
                                     share_max=float(CFG["guard_share_max"]))
        report[tag] = {"val_views": int(len(val)), "distinct_classes": int(np.unique(pred).size),
                       "top1": float(np.mean(pred == truth_all[val])), "most_common_class": most,
                       "most_common_top1": float(np.mean(truth_all[val] == most)), "problems": reasons}
        if arm == G.ARM_BINS:
            _, k = G.decode_bins(outputs["class_logits"], outputs["bin_logits"], K)
            report[tag]["distinct_bins"] = int(np.unique(k).size)
        problems += [f"{tag}: {r}" for r in reasons]
    path = _out(ctx) / "guard_report.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"  guard (reported only): {len(report)} arms on {len(val)} validation views, {len(problems)} note(s)")
    return {"guard_report": _rel(ctx, path), "guard_notes": problems}


def _native_pass(ctx: Context, name: str, backends: List[str], seed: int, scene: Path, views: Path, rows: int,
                 ref_native: Dict[str, np.ndarray], ref_python: Dict[str, np.ndarray],
                 python_feats: np.ndarray, model_seed: int) -> Dict[str, Any]:
    """One nosp_x157_infer pass: per-variant statistics, and each variant's outputs checked against ONNX Runtime
    (a) on the tool's own native features (the network alone) and (b) on the Python features that the scored
    predictions use (end to end, features included). ref_native is filled on the first pass."""
    import predict_onnx as po
    lat = CFG["latency"]
    folder = _out(ctx)
    prefix = folder / name
    w_rel, w_sha = ctx.out["mlp_weights"][str(model_seed)], ctx.out["mlp_weights_sha256"][str(model_seed)]
    cmd = [fc.REPO / lat["tool"], "--weights", ctx.root / w_rel,
           "--weights-sha256", w_sha, "--scene", scene, "--views", views, "--rows", str(rows),
           "--backends", ",".join(backends), "--iters", str(int(lat["iters"])), "--warmup", str(int(lat["warmup"])),
           "--rounds", str(int(lat["rounds"])), "--seed", str(int(seed)), "--out", prefix]
    if int(lat["pin_core"]) >= 0:
        cmd += ["--pin-core", str(int(lat["pin_core"]))]
    fc.run(cmd, log=folder / f"{name}.log")
    meta = json.loads(Path(f"{prefix}_meta.json").read_text(encoding="utf-8"))
    if meta.get("weights_sha256") != w_sha:
        raise fc.StepFailed(f"the tool loaded weights {meta.get('weights_sha256')}, exported {w_sha}")
    native_feats = NI.read_features_f32(Path(f"{prefix}_features.f32"), rows, python_feats.shape[1])
    feature_diff = NI.max_abs_diff(native_feats, python_feats)
    if feature_diff > float(lat["feature_tol"]):
        raise fc.StepFailed(f"native features differ from idea 16's Python features by {feature_diff:.3g} "
                            f"(tolerance {lat['feature_tol']})")
    if not ref_native:
        ref_native.update(po.run_onnx(ctx.root / ctx.out["onnx"][G.run_tag(G.ARM_BINS, model_seed)],
                                      {G.INPUT_NAME: native_feats}))
    calls = NI.read_calls_csv(Path(f"{prefix}_calls.csv"))
    decisions = NI.read_decisions_csv(Path(f"{prefix}_decisions.csv"))
    tol = float(lat["check_tol"])
    variants: Dict[str, Any] = {}
    for i, v in enumerate(meta["variants"]):
        label = v["label"]
        logits, bin_row = NI.read_outputs_f32(Path(f"{prefix}_outputs_{i}.f32"), rows, G.NORMALS, K)
        d = decisions[label]
        network = NI.check_outputs(logits, bin_row, d["class"], d["bin"], ref_native["class_logits"],
                                   ref_native["bin_logits"], tol)
        end_to_end = NI.check_outputs(logits, bin_row, d["class"], d["bin"], ref_python["class_logits"],
                                      ref_python["bin_logits"], tol + 100.0 * float(lat["feature_tol"]))
        ok, why = NI.variant_eligible(network, rows, tol)
        if ok and (end_to_end["class_disagree_clear"] or end_to_end["bin_disagree_clear"]):
            ok, why = False, (f"native decision differs from the scored prediction on "
                              f"{end_to_end['class_disagree_clear']} normals and {end_to_end['bin_disagree_clear']} "
                              f"bins with a clear top-2 gap")
        variants[label] = {**v, "stats": NI.decision_stats(calls[label]), "check_network": network,
                           "check_end_to_end": end_to_end, "eligible": ok, "eligible_reason": why}
    return {"meta": meta, "variants": variants, "feature_max_abs_diff": feature_diff,
            "calls_csv": _rel(ctx, f"{prefix}_calls.csv")}


@guarded
def stage_latency(ctx: Context) -> Dict[str, Any]:
    """The gate's inference latency, once per seed (every seed has its own weights file): one native decision per
    view, features included. The gate takes the worst seed (the largest mean and the largest p99)."""
    require_declared_cpu_inference("latency", "the native decision of each view (CPU)")  # declared in cpu_network_work (owner item 125)
    lab = _labels(ctx)
    split = _split(ctx)
    feats = np.load(ctx.root / ctx.out["features"])
    test = np.asarray(split["test"], dtype=np.int64)
    folder = _out(ctx)
    _, target, geom = _scene(ctx)
    scene_path, views_path = folder / "scene.f64", folder / "test_views.f32"
    NI.write_scene_f64(scene_path, target=target, up=OB.WORLD_UP, centroid=geom.centroid, extents=geom.extents,
                       covariance=geom.covariance, pca_axis=geom.pca_axis)
    pose = lab.records["pose"][test]
    rows = NI.write_views_f32(views_path, np.stack([pose["posX"], pose["posY"], pose["posZ"]], axis=1), pose["fov"])
    per_seed = {str(int(s)): _latency_one_seed(ctx, int(s), feats, test, scene_path, views_path, rows)
                for s in ctx.p["seeds"]}
    return _latency_outputs(ctx, per_seed)


def _latency_one_seed(ctx: Context, model_seed: int, feats: np.ndarray, test: np.ndarray, scene_path: Path,
                      views_path: Path, rows: int) -> Dict[str, Any]:
    """One seed's native passes (its own weights file; the same scene and held-out poses for every seed).

    Select pass: nosp_x157_infer times every configured backend (AVX2, and the scalar path that is the fallback),
    one call per view at batch 1 over the held-out camera poses. Each call is timed in two parts: building the 30
    features from the pose, then the network + decode. Each backend's outputs are checked against ONNX Runtime on
    every held-out row. Confirm pass: the gated backend twice (A/A) with another seed; the first run is gated:
    mean and p99 of feature + network. If the CPU has no AVX2 + FMA the gated backend runs the scalar fallback,
    which is recorded (inference_fallback_used)."""
    import predict_onnx as po
    lat = CFG["latency"]
    folder = _out(ctx)
    ref_python = po.run_onnx(ctx.root / ctx.out["onnx"][G.run_tag(G.ARM_BINS, model_seed)],
                             {G.INPUT_NAME: feats[test]})
    ref_native: Dict[str, np.ndarray] = {}

    backends = NI.parse_backends(lat["backends"])
    sel = _native_pass(ctx, f"select_s{model_seed}", backends, int(lat["seed"]), scene_path, views_path, rows,
                       ref_native, ref_python, feats[test], model_seed)
    gated_backend = str(lat["gated_backend"])
    conf = _native_pass(ctx, f"confirm_s{model_seed}", [gated_backend, gated_backend], int(lat["confirm_seed"]),
                        scene_path, views_path, rows, ref_native, ref_python, feats[test], model_seed)
    gated = NI.gated_variant(conf["meta"])
    labels = [v["label"] for v in conf["meta"]["variants"]]
    for label in labels:
        if not conf["variants"][label]["eligible"]:
            raise fc.StepFailed(f"confirmation run {label}: {conf['variants'][label]['eligible_reason']}")
    a, b = conf["variants"][labels[0]]["stats"], conf["variants"][labels[1]]["stats"]
    aa = NI.aa_ratio(a["total"], b["total"])
    scalar = next((v["stats"] for v in sel["variants"].values() if v["used"] == "scalar" and v["eligible"]), None)

    record = {
        "gated_backend_requested": gated["requested"], "gated_backend_used": gated["used"],
        "fallback_used": gated["fallback"], "fallback_reason": gated["reason"],
        "backend": "hand-written AVX2 + FMA MLP" if gated["used"] == "avx2" else "portable scalar MLP (fallback)",
        "threads": 1, "batch": 1, "precision": "fp32", "provider": "none (native C++)",
        "timer": conf["meta"].get("timer"), "timed_region": conf["meta"].get("timed_region"),
        "pin_core": conf["meta"].get("pin_core"), "cpu_avx2_fma": conf["meta"].get("cpu_avx2_fma"),
        "weights_sha256": conf["meta"].get("weights_sha256"),
        "declared_p99_limit_us": float(lat["declared_p99_limit_us"]),
        "feature_max_abs_diff": max(sel["feature_max_abs_diff"], conf["feature_max_abs_diff"]),
        "select": sel["variants"], "confirm": {"a": a, "b": b, "aa_p50_ratio": aa,
                                               "checks": {k: {kk: v[kk] for kk in ("check_network", "check_end_to_end")}
                                                          for k, v in conf["variants"].items()}},
        "scalar_fallback_measured": scalar,
        "calls_csv": {"select": sel["calls_csv"], "confirm": conf["calls_csv"]},
    }
    report = folder / f"latency_report_s{model_seed}.json"
    report.write_text(json.dumps(record, indent=2), encoding="utf-8")
    if scalar is not None:
        ctx.metrics[f"scalar_fallback_latency_p50_us_s{model_seed}"] = round(scalar["total"]["p50_us"], 3)
        ctx.metrics[f"scalar_fallback_latency_p99_us_s{model_seed}"] = round(scalar["total"]["p99_us"], 3)
    print(f"  latency seed {model_seed} ({record['backend']}): decision mean {a['total']['mean_us']:.2f} us, p50 "
          f"{a['total']['p50_us']:.2f}, p95 {a['total']['p95_us']:.2f}, p99 {a['total']['p99_us']:.2f}; features p50 "
          f"{a['feature']['p50_us']:.2f}, network p50 {a['network']['p50_us']:.2f}; A/A {aa:.3f}")
    return {"record": {k: v for k, v in record.items() if k != "select"}, "a": a, "aa": aa,
            "fallback": bool(gated["fallback"]), "report": _rel(ctx, report),
            "feature_max_abs_diff": record["feature_max_abs_diff"], "scalar": scalar}


def _latency_outputs(ctx: Context, per_seed: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """The gate's latency metrics take the WORST seed: the largest mean, p50, p95, p99 of one decision (features +
    network + decode), the largest A/A ratio. `latency` keeps the worst seed's full record; each seed's own numbers
    are under `per_seed` (the verdict reads them row by row)."""
    stats = {s: p["a"] for s, p in per_seed.items()}
    worst = max(stats, key=lambda s: stats[s]["total"]["mean_us"])
    a = stats[worst]
    def worst_of(fn):
        return max(fn(v) for v in stats.values())
    ctx.metrics.update(
        inference_latency_us=round(worst_of(lambda v: v["total"]["mean_us"]), 3),
        inference_latency_p50_us=round(worst_of(lambda v: v["total"]["p50_us"]), 3),
        inference_latency_p95_us=round(worst_of(lambda v: v["total"]["p95_us"]), 3),
        inference_latency_p99_us=round(worst_of(lambda v: v["total"]["p99_us"]), 3),
        feature_latency_mean_us=round(worst_of(lambda v: v["feature"]["mean_us"]), 3),
        feature_latency_p50_us=round(worst_of(lambda v: v["feature"]["p50_us"]), 3),
        feature_latency_p95_us=round(worst_of(lambda v: v["feature"]["p95_us"]), 3),
        feature_latency_p99_us=round(worst_of(lambda v: v["feature"]["p99_us"]), 3),
        network_latency_mean_us=round(worst_of(lambda v: v["network"]["mean_us"]), 3),
        network_latency_p50_us=round(worst_of(lambda v: v["network"]["p50_us"]), 3),
        network_latency_p95_us=round(worst_of(lambda v: v["network"]["p95_us"]), 3),
        network_latency_p99_us=round(worst_of(lambda v: v["network"]["p99_us"]), 3),
        feature_share_of_mean=round(worst_of(lambda v: v["feature_share_of_mean"]), 4),
        inference_latency_aa_p50_ratio=round(max(p["aa"] for p in per_seed.values()), 4),
        inference_fallback_used=1.0 if any(p["fallback"] for p in per_seed.values()) else 0.0,
        native_feature_max_abs_diff=max(p["feature_max_abs_diff"] for p in per_seed.values()))
    worst_rec = per_seed[worst]
    seeds_out = {s: {"mean_us": p["a"]["total"]["mean_us"], "p50_us": p["a"]["total"]["p50_us"],
                     "p99_us": p["a"]["total"]["p99_us"], "aa_p50_ratio": p["aa"], "fallback": p["fallback"],
                     "report": p["report"], "a": p["a"]} for s, p in per_seed.items()}
    return {"latency": {**worst_seed_record(worst_rec), "worst_seed": int(worst), "per_seed": seeds_out},
            "latency_report": {s: p["report"] for s, p in per_seed.items()}}


def worst_seed_record(p: Dict[str, Any]) -> Dict[str, Any]:
    """The record of one seed as the breakdown and the report show it (without the per-call data)."""
    rec = dict(p["record"])
    rec["confirm"] = {**rec["confirm"], "a": p["a"], "aa_p50_ratio": p["aa"]}
    return rec


@guarded
def stage_predict(ctx: Context) -> Dict[str, Any]:
    """Held-out (test) views: the ONNX of each arm -> CSV v1; the always-most-common-class ablation -> CSV v1."""
    require_declared_cpu_inference("predict", "the test-view predictions (ONNX Runtime, CPU)")  # declared in cpu_network_work (owner item 125)
    import predict_onnx as po
    lab = _labels(ctx)
    split = _split(ctx)
    feats = np.load(ctx.root / ctx.out["features"])
    test = [int(v) for v in split["test"]]
    folder = _out(ctx)
    dataset = Path(ctx.out["dataset"])
    csvs: Dict[str, str] = {}
    provenance: List[Dict[str, Any]] = []
    offsets = _offsets()
    decoders = {G.ARM_BINS: functools.partial(G.decode_bins_rows, offsets=offsets),
                G.ARM_JOINT: functools.partial(G.decode_joint_rows, offsets=offsets)}
    for tag, run in ctx.out["runs"].items():
        out = folder / f"pred_{tag}.csv"
        prov = po.predict(ctx.root / ctx.out["onnx"][tag], {G.INPUT_NAME: feats[test]}, test, decoders[run["arm"]],
                          mode="root", out=out, eval_dataset=dataset)
        csvs[tag] = _rel(ctx, out)
        provenance.append(prov.__dict__)
    train = np.asarray(split["train"], dtype=np.int64)
    cls = G.most_common_class(lab.normal[train])
    t_const = G.constant_offset(lab.normal[train], lab.t[train], cls)
    out = folder / f"pred_{G.ARM_CONST}.csv"
    sha = po.sha256_file(dataset)
    po.write_predictions_csv(out, "root", G.constant_rows(test, cls, t_const), onnx=Path("none"),
                             model_sha256="constant-most-common-class", train_sha256=sha, eval_sha256=sha)
    csvs[G.ARM_CONST] = _rel(ctx, out)
    return {"predictions": csvs, "prediction_provenance": provenance, "constant_class": cls, "constant_t": t_const}


@guarded
def stage_eval(ctx: Context) -> Dict[str, Any]:
    """nosp_pred_eval (rebuild + trace of each arm's own planes), and the PCA best-offset planes."""
    import predict_onnx as po
    exe = fc.REPO / CFG["tool"]
    lab = _labels(ctx)
    split = _split(ctx)
    test = [int(v) for v in split["test"]]
    folder = _out(ctx)
    views: Dict[str, str] = {}
    for arm, rel in ctx.out["predictions"].items():
        views[arm] = _score(ctx, exe, Path(ctx.out["dataset"]), ctx.root / rel, folder / arm, arm)
    labp = _labels(ctx, "dataset_pca", F.PCA)
    if not np.array_equal(lab.records["pose"], labp.records["pose"]):
        raise Incomplete("the PCA dataset holds different camera poses than the free-oriented dataset; "
                         "regenerate with the same parameters")
    if not np.array_equal(lab.records["sahCost"], labp.records["sahCost"]):
        raise Incomplete("the PCA dataset's SAH costs differ from the free-oriented dataset's")
    pca_views = [v for v in test if labp.valid[v]]
    sha = po.sha256_file(Path(ctx.out["dataset_pca"]))
    pca_csv = folder / "pca_best_offset.csv"
    po.write_predictions_csv(pca_csv, "root",
                             [[v, F.PCA.id, int(labp.normal[v]), float(labp.t[v]), 0.0, 0.0] for v in pca_views],
                             onnx=Path("none"), model_sha256="pca-best-offset-per-view",
                             train_sha256=sha, eval_sha256=sha)
    views["pca"] = _score(ctx, exe, Path(ctx.out["dataset_pca"]), pca_csv, folder / "pca", "pca")
    return {"views": views}


def _cost_breakdown(lab: F.Labels, table: Dict[int, Dict[str, float]], classes: Dict[int, int],
                    views: List[int]) -> Dict[str, float]:
    """Direction / offset split of the cost above the oracle on `views`: the predicted cost and the oracle come
    from nosp_pred_eval's table, the cheapest bin of the predicted normal from the measured label costs."""
    cube = G.cost_cube(lab.costs[views], K)
    cls = np.array([classes[v] for v in views], dtype=np.int64)
    class_best = cube[np.arange(len(views)), cls].min(axis=1)
    col = lambda name: np.array([table[v][name] for v in views], dtype=np.float64)  # noqa: E731
    # An off-grid offset (idea 130's) can beat its normal's best grid bin on a view: that view's offset loss is negative.
    return G.loss_breakdown(col("pred_cost"), class_best, col("opt_cost"), col("sah_cost_dataset"))


@guarded
def stage_eval_baselines(ctx: Context) -> Dict[str, Any]:
    """AA-SAH, PCA, the exhaustive oracle, every seed's arms, the always-most-common-class ablation, idea 130's
    reference; the 95 % range of each cost ratio (delta method over the gated views); breakdown.json.
    The gated views are the same for every seed: the held-out views where PCA and every seed's offset_bins plane
    are non-degenerate."""
    lab = _labels(ctx)
    test = [int(v) for v in _split(ctx)["test"]]
    seeds = [int(s) for s in ctx.p["seeds"]]
    tables = {key: G.read_views_csv(ctx.root / rel) for key, rel in ctx.out["views"].items()}
    pca, const = tables["pca"], tables[G.ARM_CONST]
    bins_key = {s: G.run_tag(G.ARM_BINS, s) for s in seeds}
    joint_key = {s: G.run_tag(G.ARM_JOINT, s) for s in seeds}
    gated = G.common_views(test, [pca] + [tables[bins_key[s]] for s in seeds])
    if not gated:
        raise Incomplete("no held-out view has a non-degenerate offset_bins plane for every seed and a PCA plane")
    const_views = G.common_views(gated, [const])
    if not const_views:
        raise Incomplete("the ablation has no non-degenerate held-out view to compare on")
    conf = CFG["confidence"]

    def column(table, views, name):
        return np.array([table[v][name] for v in views], dtype=np.float64)

    per_seed: Dict[str, Dict[str, Any]] = {}
    for s in seeds:
        bins, joint = tables[bins_key[s]], tables[joint_key[s]]
        joint_views = G.common_views(gated, [joint])
        bc_views = G.common_views(test, [bins, const])
        if not joint_views or not bc_views:
            raise Incomplete(f"seed {s}: an arm has no non-degenerate held-out view to compare on")
        costs = {"nosp": column(bins, gated, "pred_cost"), "aa_sah": column(bins, gated, "sah_cost_dataset"),
                 "exhaustive": column(bins, gated, "opt_cost"), "pca": column(pca, gated, "pred_cost")}
        r_aa = G.ratio_table(costs, "aa_sah")
        r_pca = G.ratio_table(costs, "pca")
        ci_kw = dict(level=float(conf["level"]))
        ci_aa = G.ratio_ci(costs["nosp"], costs["aa_sah"], **ci_kw)
        ci_pca = G.ratio_ci(costs["nosp"], costs["pca"], **ci_kw)
        joint_ratio = G.ratio_table({"joint": column(joint, joint_views, "pred_cost"),
                                     "aa": column(joint, joint_views, "sah_cost_dataset")}, "aa")["joint"]
        const_ratio = G.ratio_table({"const": column(const, const_views, "pred_cost"),
                                     "aa": column(const, const_views, "sah_cost_dataset")}, "aa")["const"]
        bc = G.ratio_table({"nosp": column(bins, bc_views, "pred_cost"), "const": column(const, bc_views, "pred_cost"),
                            "aa": column(bins, bc_views, "sah_cost_dataset")}, "aa")
        cost_split = _cost_breakdown(lab, bins, _pred_classes(ctx.root / ctx.out["predictions"][bins_key[s]]), gated)
        per_seed[str(s)] = {
            "seed": s, "arm": bins_key[s], "means": {k: float(np.mean(v)) for k, v in costs.items()},
            "nosp_vs_aa_ratio": float(r_aa["nosp"]), "nosp_vs_pca_ratio": float(r_pca["nosp"]),
            "nosp_vs_aa_ci_upper": float(ci_aa["high"]), "nosp_vs_aa_ci_lower": float(ci_aa["low"]),
            "nosp_vs_pca_ci_upper": float(ci_pca["high"]), "nosp_vs_pca_ci_lower": float(ci_pca["low"]),
            "exhaustive_vs_aa_ratio": float(r_aa["exhaustive"]), "pca_vs_aa_ratio": float(r_aa["pca"]),
            "grid_21x25_vs_aa_ratio": float(joint_ratio), "views_grid_21x25": len(joint_views),
            "views_bins_and_constant": len(bc_views),
            "unearned_nosp_vs_aa": float(bc["nosp"]), "unearned_constant_vs_aa": float(bc["const"]),
            "cost_split": cost_split, "ci_aa": ci_aa, "ci_pca": ci_pca,
        }
    const_ratio = float(G.ratio_table({"const": column(const, const_views, "pred_cost"),
                                       "aa": column(const, const_views, "sah_cost_dataset")}, "aa")["const"])
    # The worst seed: the largest cost ratio against AA-SAH. Its cost split is the one the report quotes.
    worst = max(seeds, key=lambda s: per_seed[str(s)]["nosp_vs_aa_ratio"])
    w = per_seed[str(worst)]

    # Cost breakdown of idea 130's recorded run on the same views (read only, reported), against the worst seed.
    parent: Dict[str, Any] = {"available": False}
    ref = CFG["reference"]
    p_pred, p_views, p_verdict = (fc.REPO / ref[k] for k in ("parent_predictions", "parent_views", "parent_verdict"))
    if ctx.mode == "full" and p_pred.is_file() and p_views.is_file():
        p_table, p_cls = G.read_views_csv(p_views), _pred_classes(p_pred)
        shared = [v for v in G.common_views(gated, [p_table]) if v in p_cls]
        same = shared and np.allclose([p_table[v]["sah_cost_dataset"] for v in shared],
                                      [tables[bins_key[worst]][v]["sah_cost_dataset"] for v in shared], rtol=1e-6)
        if same:
            parent = {"available": True, "idea": "130_view_param_grid_classifier", "views": len(shared),
                      "predictions_sha256": fc.sha256_file(p_pred), "views_sha256": fc.sha256_file(p_views),
                      **_cost_breakdown(lab, p_table, p_cls, shared)}
            parent["verdict_nosp_vs_aa_ratio"] = ((_read_json(p_verdict) or {}).get("key_metrics") or {}).get(
                "nosp_vs_aa_ratio")
        else:
            parent["reason"] = "idea 130's recorded views are not the views of this run"
    else:
        parent["reason"] = "quick run, or idea 130's full run is not on disk"

    lat = ctx.out["latency"]
    a = lat["confirm"]["a"]
    training = ctx.out["training"]
    est = ctx.out.get("estimate_report") or {}
    runs = ctx.out.get("runs") or {}
    breakdown = {
        "idea": IDEA.name, "mode": ctx.mode, "gated_arm": G.ARM_BINS, "seeds": seeds, "views": len(gated),
        "worst_seed_cost": worst,
        "cost": {**w["cost_split"], "note": "shares of the pooled AA-SAH cost of the worst seed; lost_to_direction + "
                                             "lost_to_offset = gap_to_oracle"},
        "cost_by_seed": {str(s): per_seed[str(s)]["cost_split"] for s in seeds},
        "cost_parent_130": parent,
        "arms_vs_aa_worst_seed": {"offset_bins": w["nosp_vs_aa_ratio"], "grid_21x25": w["grid_21x25_vs_aa_ratio"],
                                  "constant_most_common": const_ratio, "exhaustive_oracle": w["exhaustive_vs_aa_ratio"],
                                  "pca": w["pca_vs_aa_ratio"]},
        "confidence": {**conf, "per_seed": {str(s): {"aa": [per_seed[str(s)]["nosp_vs_aa_ci_lower"],
                                                              per_seed[str(s)]["nosp_vs_aa_ci_upper"]],
                                                     "pca": [per_seed[str(s)]["nosp_vs_pca_ci_lower"],
                                                             per_seed[str(s)]["nosp_vs_pca_ci_upper"]]}
                                                for s in seeds}},
        "time_per_decision_us": {"total": a["total"], "feature": a["feature"], "network": a["network"],
                                 "feature_share_of_mean": a["feature_share_of_mean"],
                                 "backend": lat["backend"], "fallback_used": lat["fallback_used"],
                                 "scalar_fallback": lat.get("scalar_fallback_measured"),
                                 "declared_p99_limit_us": lat["declared_p99_limit_us"],
                                 "worst_seed_latency": lat["worst_seed"]},
        "training": {"device": training["device"], "device_name": training["device_name"],
                     "seconds": {tag: r["summary"].get("train_seconds") for tag, r in runs.items()},
                     "network_rows": {tag: r["summary"].get("network_rows") for tag, r in runs.items()},
                     "estimated_seconds_stage": (est.get("estimated_seconds") or {}).get("train_bins")},
        "cpu_network_work": CFG["cpu_network_work"],
    }
    bpath = ctx.root / "breakdown.json"
    bpath.write_text(json.dumps(breakdown, indent=2), encoding="utf-8")

    def worst_of(key):
        return max(p[key] for p in per_seed.values())

    ctx.metrics.update(
        views_test=len(test), views_scored=len(gated),
        views_grid_21x25=min(p["views_grid_21x25"] for p in per_seed.values()), views_constant_most_common=len(const_views),
        views_bins_and_constant=min(p["views_bins_and_constant"] for p in per_seed.values()),
        mean_cost_aa_sah=round(w["means"]["aa_sah"], 3), mean_cost_pca=round(w["means"]["pca"], 3),
        mean_cost_exhaustive=round(w["means"]["exhaustive"], 3), mean_cost_nosp=round(w["means"]["nosp"], 3),
        nosp_vs_aa_ratio=round(worst_of("nosp_vs_aa_ratio"), 4), nosp_vs_pca_ratio=round(worst_of("nosp_vs_pca_ratio"), 4),
        nosp_vs_aa_ci_upper=round(worst_of("nosp_vs_aa_ci_upper"), 4),
        nosp_vs_pca_ci_upper=round(worst_of("nosp_vs_pca_ci_upper"), 4),
        exhaustive_vs_aa_ratio=round(w["exhaustive_vs_aa_ratio"], 4),
        grid_21x25_vs_aa_ratio=round(worst_of("grid_21x25_vs_aa_ratio"), 4),
        constant_most_common_vs_aa_ratio=round(const_ratio, 4),
        unearned_nosp_vs_aa=round(worst_of("unearned_nosp_vs_aa"), 4),
        unearned_constant_vs_aa=round(const_ratio, 4),
        gap_to_oracle=round(w["cost_split"]["gap_to_oracle"], 5),
        lost_to_direction=round(w["cost_split"]["lost_to_direction"], 5),
        lost_to_offset=round(w["cost_split"]["lost_to_offset"], 5),
        cell_hit_rate=round(w["cost_split"]["cell_hit_rate"], 4))

    p_line = (f"| idea 130 (its finished full run, per-class sigmoid offset; read, not re-run) | {parent['views']} | - | "
              f"{parent['model_vs_aa']:.4f} | - | reference |" if parent["available"] else
              f"| idea 130 (reference) | - | - | not available: {parent['reason']} | - | reference |")
    lines = [
        "# Idea 157: grid classifier with offset bins, baselines (bunny, measured)", "",
        f"Gated set: {len(gated)} of {len(test)} held-out views (PCA and every seed's offset_bins plane non-degenerate; "
        "the same views for every seed). Every cost is nosp_pred_eval's rebuild + ray trace.",
        "",
        "| Arm | Seed | Views | Mean traversal cost | cost / AA-SAH | 95 % range (AA) | cost / PCA | 95 % range (PCA) | role |",
        "|---|---:|---:|---:|---:|---|---:|---|---|",
        f"| AA-SAH (tool SAH baseline) | - | {len(gated)} | {w['means']['aa_sah']:.3f} | 1.0000 | - | "
        f"{w['means']['aa_sah'] / w['means']['pca']:.4f} | - | baseline |",
        f"| PCA family (best offset per view) | - | {len(gated)} | {w['means']['pca']:.3f} | {w['pca_vs_aa_ratio']:.4f} | "
        f"- | 1.0000 | - | baseline |",
        f"| Exhaustive family-3 search (oracle) | - | {len(gated)} | {w['means']['exhaustive']:.3f} | "
        f"{w['exhaustive_vs_aa_ratio']:.4f} | - | - | - | reported |",
    ]
    for s in seeds:
        p = per_seed[str(s)]
        lines.append(
            f"| **offset_bins (21 normals + 21 x {K} offset bins)** | {s} | {len(gated)} | {p['means']['nosp']:.3f} | "
            f"**{p['nosp_vs_aa_ratio']:.4f}** | {p['ci_aa']['low']:.4f} to {p['ci_aa']['high']:.4f} | "
            f"**{p['nosp_vs_pca_ratio']:.4f}** | {p['ci_pca']['low']:.4f} to {p['ci_pca']['high']:.4f} | gated |")
    for s in seeds:
        p = per_seed[str(s)]
        lines.append(f"| grid_21x25 (one joint softmax) | {s} | {p['views_grid_21x25']} | - | "
                     f"{p['grid_21x25_vs_aa_ratio']:.4f} | - | - | - | reported |")
    lines += [
        f"| always most common class (ablation) | - | {len(const_views)} | - | {const_ratio:.4f} | - | - | - | "
        "reported |",
    ]
    for s in seeds:
        p = per_seed[str(s)]
        lines.append(f"| offset_bins vs ablation on the same views | {s} | {p['views_bins_and_constant']} | - | nosp "
                     f"{p['unearned_nosp_vs_aa']:.4f}, ablation {p['unearned_constant_vs_aa']:.4f} | - | - | - | "
                     "unearned check |")
    lines += [
        p_line,
        "",
        f"- Worst seed {worst}: cost above the oracle (share of the AA-SAH cost) {100 * w['cost_split']['gap_to_oracle']:.2f} %, "
        f"of which direction {100 * w['cost_split']['lost_to_direction']:.2f} % and offset "
        f"{100 * w['cost_split']['lost_to_offset']:.2f} %"
        + (f"; idea 130 on the same views: direction {100 * parent['lost_to_direction']:.2f} %, offset "
           f"{100 * parent['lost_to_offset']:.2f} %." if parent["available"] else "."),
        f"- One native decision ({lat['backend']}, 1 thread, batch 1, fallback used: {lat['fallback_used']}), worst "
        f"seed {lat['worst_seed']}: mean **{a['total']['mean_us']:.3f} us** (gated, < 100 us), p50 "
        f"{a['total']['p50_us']:.3f}, p95 {a['total']['p95_us']:.3f}, p99 **{a['total']['p99_us']:.3f}** (gated, < "
        f"{lat['declared_p99_limit_us']} us); A/A p50 ratio {lat['confirm']['aa_p50_ratio']:.3f}.",
        f"- Of which feature building: p50 {a['feature']['p50_us']:.3f}, p95 {a['feature']['p95_us']:.3f}, p99 "
        f"{a['feature']['p99_us']:.3f} us; network + decode: p50 {a['network']['p50_us']:.3f}, p95 "
        f"{a['network']['p95_us']:.3f}, p99 {a['network']['p99_us']:.3f} us. Timed region: {lat['timed_region']}.",
        f"- Training device: {training['device']} ({training['device_name']}), {training['torch_build']}, "
        f"{training['precision']}; CPU fallback: {training['cpu_fallback']}; seeds {seeds}.",
        "- Network on the CPU (declared in the config): " + "; ".join(x["where"] for x in CFG["cpu_network_work"]) + ".",
        f"- View smoothness (gate wording) is a training term, weight {CFG['network']['lambda_smooth']}: reported, "
        "not gated.",
    ]
    report = _out(ctx) / "baselines_report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines) + "\n")
    return {"report": _rel(ctx, report), "breakdown": _rel(ctx, bpath), "parent_reference": parent,
            "per_seed": per_seed, "worst_seed": worst}


def stage_verdict(ctx: Context) -> Dict[str, Any]:
    """GateSpec decision on the offset_bins arm: one row per seed. The spec's rule is "every" row, so the verdict is
    the worst seed (PLAYGROUND_RULES section 16: worst of 3 seeds, the confidence range's upper end below 1)."""
    seeds = [int(s) for s in ctx.p["seeds"]]
    per = ctx.out["per_seed"]
    lat = ctx.out["latency"]["per_seed"]
    rows: List[Dict[str, Any]] = []
    for s in seeds:
        p, lt = per[str(s)], lat[str(s)]
        rows.append({"unit": f"seed {s}", "nosp_vs_aa_ratio": p["nosp_vs_aa_ratio"],
                     "nosp_vs_pca_ratio": p["nosp_vs_pca_ratio"], "nosp_vs_aa_ci_upper": p["nosp_vs_aa_ci_upper"],
                     "nosp_vs_pca_ci_upper": p["nosp_vs_pca_ci_upper"], "inference_latency_us": lt["mean_us"],
                     "inference_latency_p99_us": lt["p99_us"]})
    # One decided row: the worst seed (each metric's largest value). Every seed must pass; the counts show the seeds.
    result = G.GATE_SPEC.evaluate([G.worst_seed_row(rows, need=len(seeds))], expected=1)
    seeds_ok = sum(1 for r in rows if G.GATE_SPEC.unit_passes(r))
    result = dataclasses.replace(result, passed=seeds_ok, total=len(seeds),
                                 detail=(f"every seed must satisfy "
                                         f"{' and '.join(c.describe() for c in G.GATE_SPEC.criteria)}: "
                                         f"{seeds_ok}/{len(seeds)} seeds pass (the worst seed decides)"))
    unearned_seeds = [s for s in seeds if per[str(s)]["unearned_constant_vs_aa"] <= per[str(s)]["unearned_nosp_vs_aa"]]
    unearned = bool(unearned_seeds)
    passed = result.verdict == "PASS"
    training = ctx.out.get("training") or {}
    ctx.metrics["pass_unearned"] = 1.0 if (passed and unearned) else 0.0
    if passed and unearned:
        word = (f"UNEARNED PASS: the always-most-common-class ablation is at least as good on the same views for seed(s) "
                f"{unearned_seeds}")
    elif passed:
        word = "PASS earned: offset_bins beats the ablation on the same views for every seed"
    elif unearned:
        word = f"FAIL; the ablation is at least as good on the same views for seed(s) {unearned_seeds}"
    else:
        word = "FAIL; offset_bins beats the ablation on the same views for every seed"
    per_text = "; ".join(
        f"seed {r['unit'][5:]}: aa {r['nosp_vs_aa_ratio']} (95 % upper {r['nosp_vs_aa_ci_upper']}), pca "
        f"{r['nosp_vs_pca_ratio']} (upper {r['nosp_vs_pca_ci_upper']}), decision mean {r['inference_latency_us']} us, "
        f"p99 {r['inference_latency_p99_us']} us" for r in rows)
    return ctx.decide_gate(
        result, report=ctx.out.get("report"),
        note=(f"{G.DECLARED}; worst of {len(seeds)} seeds {seeds}: {per_text}; {word}; guard notes (reported only): "
              f"{ctx.out.get('guard_notes') or 'none'}; latency backend {ctx.out['latency'].get('backend')}, fallback "
              f"used: {ctx.out['latency'].get('fallback_used')}; gap to the oracle (worst seed) "
              f"{ctx.metrics.get('gap_to_oracle')} (direction {ctx.metrics.get('lost_to_direction')}, offset "
              f"{ctx.metrics.get('lost_to_offset')}); trained on {training.get('device')} "
              f"({training.get('device_name')}); CPU network work is declared in the config; view smoothness is a "
              f"training term (lambda_smooth={CFG['network']['lambda_smooth']}), reported, not gated"))


# ---------------------------------------------------------------------------
# Pipeline assembly
# ---------------------------------------------------------------------------

PARAMS = Params(
    common=dict(config=CFG, shells=CFG["common"]["shells"], datagen_seed=int(CFG["common"]["datagen_seed"]),
                split=CFG["common"]["split"]),
    full=dict(views=int(CFG["full"]["views"]), rays=int(CFG["full"]["rays"]),
              seeds=list(CFG["full"]["seeds"]), epochs=int(CFG["full"]["epochs"])),
    quick=dict(views=int(CFG["quick"]["views"]), rays=int(CFG["quick"]["rays"]),
               seeds=list(CFG["quick"]["seeds"]), epochs=int(CFG["quick"]["epochs"])),
)

PIPE = Pipeline(
    IDEA,
    gate=G.GATE,
    gate_spec=G.GATE_SPEC,
    params=PARAMS,
    stages=[
        Stage("source", stage_source, "pins of the reused files, the evaluator and the latency tool, read"),
        S.datagen(families=FAM.name),
        stage_pca_dataset(),
        Stage("split", stage_split, "train / val / test (idea 16's interleaved split)"),
        Stage("geometry_features", stage_geometry_features, "bunny descriptors and the 30-d view features"),
        Stage("estimate", stage_estimate, "network rows and seconds per stage, from a measured rate"),
        Stage("train_bins", stage_train_bins, "offset_bins and grid_21x25 on the measured labels, on the GPU"),
        Stage("export_onnx", stage_export_onnx, "ONNX + provenance + the native weights file and its sha256"),
        Stage("guard", stage_guard, "network-must-decide on the validation views (reported only)"),
        Stage("latency", stage_latency, "native decision per view: features + network, AVX2 / scalar fallback, A/A"),
        Stage("predict", stage_predict, "test views: the ONNX of each arm, and the most-common-class ablation"),
        Stage("eval", stage_eval, "nosp_pred_eval for every arm and for the PCA planes"),
        Stage("eval_baselines", stage_eval_baselines, "AA-SAH / PCA / exhaustive / arms + reference + breakdown.json"),
        Stage("verdict", stage_verdict, "GateSpec decision on offset_bins"),
    ],
)


def main() -> None:
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()


if __name__ == "__main__":
    main()
