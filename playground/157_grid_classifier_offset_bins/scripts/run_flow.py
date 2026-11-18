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
  estimate          network rows and seconds per stage, scaled from a measured rate; stops a stage that would take hours
  train_bins        offset_bins and grid_21x25 on the measured labels, on the GPU
  export_onnx       ONNX per arm + provenance; the native weights file and its sha256
  guard             network-must-decide on the VALIDATION views (reported only)
  latency           native decision per view: features and network timed apart, AVX2 and the scalar fallback, A/A
  predict           test views: the ONNX of each arm -> CSV v1; the most-common-class ablation -> CSV v1
  eval              nosp_pred_eval for every arm and for the PCA best-offset planes
  eval_baselines    AA-SAH, PCA, exhaustive (oracle), each arm, idea 130's reference; breakdown.json
  verdict           GateSpec on offset_bins

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""

from __future__ import annotations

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
    rows = G.estimate_rows(int(sizes["train"]), int(sizes["val"]), int(sizes["test"]), int(ctx.p["epochs"]),
                           arms=len(ARMS), smooth=float(CFG["network"]["lambda_smooth"]) > 0.0)
    rate, source = None, "no measured rate yet (run --quick first)"
    quick_root = fc.output_root(ctx.idea, "quick")
    own = sorted(quick_root.glob(f"*_train_bins/{G.ARM_BINS}_train_summary.json"))
    summary = _read_json(own[0]) if own else None
    if summary and summary.get("seconds_per_network_row"):
        rate = float(summary["seconds_per_network_row"])
        source = (f"this idea's quick run ({summary.get('network_rows')} rows in {summary.get('train_seconds')} s on "
                  f"{summary.get('device_name')}; start-up dominated, so an upper estimate)")
    else:
        parent = _read_json(fc.REPO / CFG["reference"]["parent_train_summary"])
        if parent and parent.get("train_seconds") and parent.get("train_views"):
            parent_rows = int(parent["epochs"]) * (2 * int(parent["train_views"]) + int(parent["val_views"]))
            rate = float(parent["train_seconds"]) / parent_rows
            source = (f"idea 130's full run ({parent_rows} rows in {parent['train_seconds']} s on "
                      f"{parent.get('device_name')}; same body, smaller heads)")
    seconds = G.estimate_seconds(rows, rate, float(est["fixed_train_seconds"]))
    report = {"mode": ctx.mode, "sizes": sizes, "epochs": int(ctx.p["epochs"]), "arms": list(ARMS),
              "network_rows": rows, "seconds_per_network_row": rate, "rate_source": source,
              "estimated_seconds": seconds, "max_stage_seconds": float(est["max_stage_seconds"]),
              "device": {"train_bins": "GPU (gpu_train.resolve_device)", "export_onnx": "CPU (ONNX Runtime, one batch)",
                         "guard": "CPU (ONNX Runtime, one batch)", "predict": "CPU (ONNX Runtime, one batch)",
                         "latency": "CPU (native tool; timed calls, not counted here)"},
              "latency_calls": int(CFG["latency"]["iters"]) * (len(CFG["latency"]["backends"]) + 2)}
    path = _out(ctx) / "estimate.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, n in rows.items():
        s = seconds[name]
        print(f"  estimate: {name}: {n} network rows, " + ("unknown seconds" if s is None else f"about {s:.1f} s"))
    print(f"  estimate: rate from {source}")
    slow = [f"{k} ({v:.0f} s)" for k, v in seconds.items() if v is not None and v > float(est["max_stage_seconds"])]
    if slow:
        raise fc.StepFailed("estimated above the limit of " + str(est["max_stage_seconds"]) + " s: " + ", ".join(slow)
                            + "; fix the stage before the run")
    for name, n in rows.items():
        ctx.metrics[f"estimate_rows_{name}"] = float(n)
    if seconds["train_bins"] is not None:
        ctx.metrics["estimate_seconds_train_bins"] = round(float(seconds["train_bins"]), 2)
    return {"estimate": _rel(ctx, path), "estimate_report": report}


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
    seed = int(ctx.p["seeds"][0])
    ckpts: Dict[str, str] = {}
    summaries: Dict[str, Any] = {}
    # Classes of views outside the split are never indexed; the clip only keeps the tensors valid.
    targets = {G.ARM_BINS: (np.clip(lab.normal, 0, G.NORMALS - 1), reg_normal),
               G.ARM_JOINT: (np.clip(lab.best_index, 0, G.NORMALS * K - 1), reg_joint)}
    for arm in ARMS:
        cls_target, reg_cls = targets[arm]
        model, summary = G.train_offset_bins_net(
            arm, feats, cls_target, bin_target if arm == G.ARM_BINS else None, reg_cls, reg_joint, weight,
            split["train"], split["val"], pair_of, offset_count=K, seed=seed, epochs=int(ctx.p["epochs"]),
            hidden=int(net["hidden"]), batch=int(net["batch"]), lr=float(net["learning_rate"]),
            lambda_cost=float(net["lambda_cost"]), lambda_smooth=float(net["lambda_smooth"]),
            lambda_bin_ce=float(net["lambda_bin_ce"]), lambda_bin_regret=float(net["lambda_bin_regret"]),
            bin_label_smoothing=float(net["bin_label_smoothing"]), device=device)
        ckpt = folder / f"{arm}_model.pt"
        torch.save({k: v.detach().cpu() for k, v in model.state_dict().items()}, ckpt)
        (folder / f"{arm}_train_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        ckpts[arm] = _rel(ctx, ckpt)
        summaries[arm] = {k: v for k, v in summary.items() if k != "history"}
        ctx.metrics[f"val_top1_{arm}"] = round(float(summary["val_top1"]), 4)
        ctx.metrics[f"val_decoded_regret_{arm}"] = round(float(summary["best_val_decoded_regret"]), 6)
        ctx.metrics[f"train_seconds_{arm}"] = float(summary["train_seconds"])
        ctx.metrics[f"train_network_rows_{arm}"] = float(summary["network_rows"])
    training = {k: device[k] for k in ("device", "device_name", "torch_build", "cpu_fallback", "device_reason")}
    training["precision"] = "fp32 (TF32 off)"
    ctx.metrics["train_cpu_fallback"] = 1.0 if device["cpu_fallback"] else 0.0
    print(f"  training: {training['device']} ({training['device_name']}), {training['torch_build']}, "
          f"{training['precision']}")
    return {"checkpoints": ckpts, "seed": seed, "train_summary": summaries, "training": training}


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
    weights_rel, weights_sha = None, None
    for arm, ckpt_rel in ctx.out["checkpoints"].items():
        ckpt = ctx.root / ckpt_rel
        model = G.build_net(arm, in_dim=feats_dim, hidden=int(net["hidden"]), offset_count=K)
        model.load_state_dict(torch.load(ckpt, map_location="cpu"))
        path = folder / f"{arm}.onnx"
        G.export_onnx(model, arm, feats_dim, path)
        stamp_onnx(path, provenance_for_dataset(Path(ctx.out["dataset"]), ckpt))
        onnx_rel[arm] = _rel(ctx, path)
        ctx.metrics[f"onnx_size_bytes_{arm}"] = path.stat().st_size
        if arm == G.ARM_BINS:
            wpath = folder / f"{arm}.x157w"
            dims = NI.write_weights({k: v.numpy() for k, v in model.state_dict().items()}, wpath, bins=K,
                                    t_lo=G.T_LO, t_hi=G.T_HI)
            weights_sha = dims["sha256"]
            if lat["weights_sha256"] and lat["weights_sha256"] != weights_sha:
                raise fc.StepFailed(f"{wpath.name} is {weights_sha}, configs/offset_bins.json latency.weights_sha256 "
                                    f"says {lat['weights_sha256']}")
            val = np.asarray(_split(ctx)["val"], dtype=np.int64)
            outputs = po.run_onnx(path, {G.INPUT_NAME: feats[val]})
            logits, bins = NI.mlp_forward(NI.read_weights(wpath, weights_sha), feats[val])
            diff = max(NI.max_abs_diff(logits, outputs["class_logits"]), NI.max_abs_diff(bins, outputs["bin_logits"]))
            ctx.metrics["weights_file_vs_onnx_max_abs"] = diff
            if diff > float(lat["check_tol"]):
                raise fc.StepFailed(f"{wpath.name} differs from {path.name} by {diff:.3g} on the validation views "
                                    f"(tolerance {lat['check_tol']})")
            (folder / f"{arm}.x157w.sha256").write_text(weights_sha + "\n", encoding="utf-8")
            weights_rel = _rel(ctx, wpath)
    if weights_rel is None:
        raise fc.StepFailed(f"no {G.ARM_BINS} checkpoint; nothing for the native tool")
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
    for arm in ARMS:
        outputs = po.run_onnx(ctx.root / ctx.out["onnx"][arm], {G.INPUT_NAME: feats[val]})
        if arm == G.ARM_BINS:
            pred, truth_all, classes = np.argmax(outputs["class_logits"], axis=1), lab.normal, G.NORMALS
        else:
            pred, truth_all, classes = np.argmax(outputs["joint_logits"], axis=1), lab.best_index, G.NORMALS * K
        most = G.most_common_class(truth_all[train], classes)
        reasons = G.network_problems(pred, truth_all[val], most, classes=classes,
                                     share_max=float(CFG["guard_share_max"]))
        report[arm] = {"val_views": int(len(val)), "distinct_classes": int(np.unique(pred).size),
                       "top1": float(np.mean(pred == truth_all[val])), "most_common_class": most,
                       "most_common_top1": float(np.mean(truth_all[val] == most)), "problems": reasons}
        if arm == G.ARM_BINS:
            _, k = G.decode_bins(outputs["class_logits"], outputs["bin_logits"], K)
            report[arm]["distinct_bins"] = int(np.unique(k).size)
        problems += [f"{arm}: {r}" for r in reasons]
    path = _out(ctx) / "guard_report.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"  guard (reported only): {len(report)} arms on {len(val)} validation views, {len(problems)} note(s)")
    return {"guard_report": _rel(ctx, path), "guard_notes": problems}


def _native_pass(ctx: Context, name: str, backends: List[str], seed: int, scene: Path, views: Path, rows: int,
                 ref_native: Dict[str, np.ndarray], ref_python: Dict[str, np.ndarray],
                 python_feats: np.ndarray) -> Dict[str, Any]:
    """One nosp_x157_infer pass: per-variant statistics, and each variant's outputs checked against ONNX Runtime
    (a) on the tool's own native features (the network alone) and (b) on the Python features that the scored
    predictions use (end to end, features included). ref_native is filled on the first pass."""
    import predict_onnx as po
    lat = CFG["latency"]
    folder = _out(ctx)
    prefix = folder / name
    cmd = [fc.REPO / lat["tool"], "--weights", ctx.root / ctx.out["mlp_weights"],
           "--weights-sha256", ctx.out["mlp_weights_sha256"], "--scene", scene, "--views", views, "--rows", str(rows),
           "--backends", ",".join(backends), "--iters", str(int(lat["iters"])), "--warmup", str(int(lat["warmup"])),
           "--rounds", str(int(lat["rounds"])), "--seed", str(int(seed)), "--out", prefix]
    if int(lat["pin_core"]) >= 0:
        cmd += ["--pin-core", str(int(lat["pin_core"]))]
    fc.run(cmd, log=folder / f"{name}.log")
    meta = json.loads(Path(f"{prefix}_meta.json").read_text(encoding="utf-8"))
    if meta.get("weights_sha256") != ctx.out["mlp_weights_sha256"]:
        raise fc.StepFailed(f"the tool loaded weights {meta.get('weights_sha256')}, exported "
                            f"{ctx.out['mlp_weights_sha256']}")
    native_feats = NI.read_features_f32(Path(f"{prefix}_features.f32"), rows, python_feats.shape[1])
    feature_diff = NI.max_abs_diff(native_feats, python_feats)
    if feature_diff > float(lat["feature_tol"]):
        raise fc.StepFailed(f"native features differ from idea 16's Python features by {feature_diff:.3g} "
                            f"(tolerance {lat['feature_tol']})")
    if not ref_native:
        ref_native.update(po.run_onnx(ctx.root / ctx.out["onnx"][G.ARM_BINS], {G.INPUT_NAME: native_feats}))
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
    """The gate's inference latency: one native decision per view, features included.

    Select pass: nosp_x157_infer times every configured backend (AVX2, and the scalar path that is the fallback),
    one call per view at batch 1 over the held-out camera poses. Each call is timed in two parts: building the 30
    features from the pose, then the network + decode. Each backend's outputs are checked against ONNX Runtime on
    every held-out row. Confirm pass: the gated backend twice (A/A) with another seed; the first run is gated:
    mean and p99 of feature + network. If the CPU has no AVX2 + FMA the gated backend runs the scalar fallback,
    which is recorded (inference_fallback_used)."""
    require_declared_cpu_inference("latency", "the native decision of each view (CPU)")  # declared in cpu_network_work (owner item 125)
    import predict_onnx as po
    lat = CFG["latency"]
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
    ref_python = po.run_onnx(ctx.root / ctx.out["onnx"][G.ARM_BINS], {G.INPUT_NAME: feats[test]})
    ref_native: Dict[str, np.ndarray] = {}

    backends = NI.parse_backends(lat["backends"])
    sel = _native_pass(ctx, "select", backends, int(lat["seed"]), scene_path, views_path, rows, ref_native,
                       ref_python, feats[test])
    gated_backend = str(lat["gated_backend"])
    conf = _native_pass(ctx, "confirm", [gated_backend, gated_backend], int(lat["confirm_seed"]), scene_path,
                        views_path, rows, ref_native, ref_python, feats[test])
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
    report = folder / "latency_report.json"
    report.write_text(json.dumps(record, indent=2), encoding="utf-8")
    ctx.metrics.update(
        inference_latency_us=round(a["total"]["mean_us"], 3),
        inference_latency_p50_us=round(a["total"]["p50_us"], 3),
        inference_latency_p95_us=round(a["total"]["p95_us"], 3),
        inference_latency_p99_us=round(a["total"]["p99_us"], 3),
        feature_latency_mean_us=round(a["feature"]["mean_us"], 3),
        feature_latency_p50_us=round(a["feature"]["p50_us"], 3),
        feature_latency_p95_us=round(a["feature"]["p95_us"], 3),
        feature_latency_p99_us=round(a["feature"]["p99_us"], 3),
        network_latency_mean_us=round(a["network"]["mean_us"], 3),
        network_latency_p50_us=round(a["network"]["p50_us"], 3),
        network_latency_p95_us=round(a["network"]["p95_us"], 3),
        network_latency_p99_us=round(a["network"]["p99_us"], 3),
        feature_share_of_mean=round(a["feature_share_of_mean"], 4),
        inference_latency_aa_p50_ratio=round(aa, 4),
        inference_fallback_used=1.0 if gated["fallback"] else 0.0,
        native_feature_max_abs_diff=record["feature_max_abs_diff"])
    if scalar is not None:
        ctx.metrics["scalar_fallback_latency_p50_us"] = round(scalar["total"]["p50_us"], 3)
        ctx.metrics["scalar_fallback_latency_p99_us"] = round(scalar["total"]["p99_us"], 3)
    print(f"  latency ({record['backend']}): decision mean {a['total']['mean_us']:.2f} us, p50 "
          f"{a['total']['p50_us']:.2f}, p95 {a['total']['p95_us']:.2f}, p99 {a['total']['p99_us']:.2f}; features p50 "
          f"{a['feature']['p50_us']:.2f}, network p50 {a['network']['p50_us']:.2f}; A/A {aa:.3f}")
    return {"latency": {k: v for k, v in record.items() if k != "select"}, "latency_report": _rel(ctx, report)}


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
    for arm, decode in decoders.items():
        out = folder / f"pred_{arm}.csv"
        prov = po.predict(ctx.root / ctx.out["onnx"][arm], {G.INPUT_NAME: feats[test]}, test, decode,
                          mode="root", out=out, eval_dataset=dataset)
        csvs[arm] = _rel(ctx, out)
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
    """AA-SAH, PCA, the exhaustive oracle, each arm, idea 130's reference; and breakdown.json: the cost lost to the
    direction vs the offset, the gap to the oracle, feature time vs network time."""
    lab = _labels(ctx)
    test = [int(v) for v in _split(ctx)["test"]]
    tables = {arm: G.read_views_csv(ctx.root / rel) for arm, rel in ctx.out["views"].items()}
    bins, joint, const, pca = (tables[G.ARM_BINS], tables[G.ARM_JOINT], tables[G.ARM_CONST], tables["pca"])
    gated = G.common_views(test, [bins, pca])
    if not gated:
        raise Incomplete("no held-out view has a non-degenerate offset_bins plane and PCA plane")
    joint_views = G.common_views(gated, [joint])
    const_views = G.common_views(gated, [const])
    bc_views = G.common_views(test, [bins, const])
    if not joint_views or not const_views or not bc_views:
        raise Incomplete("an arm has no non-degenerate held-out view to compare on")

    def column(table, views, name):
        return np.array([table[v][name] for v in views], dtype=np.float64)

    costs = {"nosp": column(bins, gated, "pred_cost"), "aa_sah": column(bins, gated, "sah_cost_dataset"),
             "exhaustive": column(bins, gated, "opt_cost"), "pca": column(pca, gated, "pred_cost")}
    r_aa = G.ratio_table(costs, "aa_sah")
    r_pca = G.ratio_table(costs, "pca")
    means = {k: float(np.mean(v)) for k, v in costs.items()}
    joint_ratio = G.ratio_table({"joint": column(joint, joint_views, "pred_cost"),
                                 "aa": column(joint, joint_views, "sah_cost_dataset")}, "aa")["joint"]
    const_ratio = G.ratio_table({"const": column(const, const_views, "pred_cost"),
                                 "aa": column(const, const_views, "sah_cost_dataset")}, "aa")["const"]
    bc = G.ratio_table({"nosp": column(bins, bc_views, "pred_cost"), "const": column(const, bc_views, "pred_cost"),
                        "aa": column(bins, bc_views, "sah_cost_dataset")}, "aa")

    # Cost breakdown of the gated arm, and of idea 130's recorded run on the same views (read only, reported).
    cost_split = _cost_breakdown(lab, bins, _pred_classes(ctx.root / ctx.out["predictions"][G.ARM_BINS]), gated)
    parent: Dict[str, Any] = {"available": False}
    ref = CFG["reference"]
    p_pred, p_views, p_verdict = (fc.REPO / ref[k] for k in ("parent_predictions", "parent_views", "parent_verdict"))
    if ctx.mode == "full" and p_pred.is_file() and p_views.is_file():
        p_table, p_cls = G.read_views_csv(p_views), _pred_classes(p_pred)
        shared = [v for v in G.common_views(gated, [p_table]) if v in p_cls]
        same = shared and np.allclose([p_table[v]["sah_cost_dataset"] for v in shared],
                                      [bins[v]["sah_cost_dataset"] for v in shared], rtol=1e-6)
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
    conf = lat["confirm"]
    a = conf["a"]
    training = ctx.out["training"]
    est = ctx.out.get("estimate_report") or {}
    summaries = ctx.out.get("train_summary") or {}
    breakdown = {
        "idea": IDEA.name, "mode": ctx.mode, "gated_arm": G.ARM_BINS, "views": len(gated),
        "cost": {**cost_split, "note": "shares of the pooled AA-SAH cost; lost_to_direction + lost_to_offset = "
                                       "gap_to_oracle"},
        "cost_parent_130": parent,
        "arms_vs_aa": {"offset_bins": r_aa["nosp"], "grid_21x25": joint_ratio, "constant_most_common": const_ratio,
                       "exhaustive_oracle": r_aa["exhaustive"], "pca": r_aa["pca"]},
        "time_per_decision_us": {"total": a["total"], "feature": a["feature"], "network": a["network"],
                                 "feature_share_of_mean": a["feature_share_of_mean"],
                                 "backend": lat["backend"], "fallback_used": lat["fallback_used"],
                                 "scalar_fallback": lat.get("scalar_fallback_measured"),
                                 "declared_p99_limit_us": lat["declared_p99_limit_us"]},
        "training": {"device": training["device"], "device_name": training["device_name"],
                     "seconds": {arm: s.get("train_seconds") for arm, s in summaries.items()},
                     "network_rows": {arm: s.get("network_rows") for arm, s in summaries.items()},
                     "estimated_seconds_stage": (est.get("estimated_seconds") or {}).get("train_bins")},
        "cpu_network_work": CFG["cpu_network_work"],
    }
    bpath = ctx.root / "breakdown.json"
    bpath.write_text(json.dumps(breakdown, indent=2), encoding="utf-8")

    ctx.metrics.update(
        views_test=len(test), views_scored=len(gated),
        views_grid_21x25=len(joint_views), views_constant_most_common=len(const_views),
        views_bins_and_constant=len(bc_views),
        mean_cost_aa_sah=round(means["aa_sah"], 3), mean_cost_pca=round(means["pca"], 3),
        mean_cost_exhaustive=round(means["exhaustive"], 3), mean_cost_nosp=round(means["nosp"], 3),
        nosp_vs_aa_ratio=round(r_aa["nosp"], 4), nosp_vs_pca_ratio=round(r_pca["nosp"], 4),
        exhaustive_vs_aa_ratio=round(r_aa["exhaustive"], 4),
        grid_21x25_vs_aa_ratio=round(joint_ratio, 4),
        constant_most_common_vs_aa_ratio=round(const_ratio, 4),
        unearned_nosp_vs_aa=round(bc["nosp"], 4), unearned_constant_vs_aa=round(bc["const"], 4),
        gap_to_oracle=round(cost_split["gap_to_oracle"], 5),
        lost_to_direction=round(cost_split["lost_to_direction"], 5),
        lost_to_offset=round(cost_split["lost_to_offset"], 5),
        cell_hit_rate=round(cost_split["cell_hit_rate"], 4))

    p_line = (f"| idea 130 (its finished full run, per-class sigmoid offset; read, not re-run) | {parent['views']} | - | "
              f"{parent['model_vs_aa']:.4f} | - | reference |" if parent["available"] else
              f"| idea 130 (reference) | - | - | not available: {parent['reason']} | - | reference |")
    lines = [
        "# Idea 157: grid classifier with offset bins, baselines (bunny, measured)", "",
        f"Gated set: {len(gated)} of {len(test)} held-out views (offset_bins and PCA both non-degenerate). "
        "Every cost is nosp_pred_eval's rebuild + ray trace.",
        "",
        "| Arm | Views | Mean traversal cost | cost / AA-SAH (own views) | cost / PCA | role |",
        "|---|---:|---:|---:|---:|---|",
        f"| AA-SAH (tool SAH baseline) | {len(gated)} | {means['aa_sah']:.3f} | 1.0000 | {means['aa_sah'] / means['pca']:.4f} | baseline |",
        f"| PCA family (best offset per view) | {len(gated)} | {means['pca']:.3f} | {r_aa['pca']:.4f} | 1.0000 | baseline |",
        f"| Exhaustive family-3 search (oracle) | {len(gated)} | {means['exhaustive']:.3f} | {r_aa['exhaustive']:.4f} | {r_pca['exhaustive']:.4f} | reported |",
        f"| **offset_bins (21 normals + 21 x {K} offset bins)** | {len(gated)} | **{means['nosp']:.3f}** | **{r_aa['nosp']:.4f}** | **{r_pca['nosp']:.4f}** | gated |",
        f"| grid_21x25 (one joint softmax) | {len(joint_views)} | - | {joint_ratio:.4f} | - | reported |",
        f"| always most common class (ablation) | {len(const_views)} | - | {const_ratio:.4f} | - | reported |",
        f"| offset_bins vs ablation on the same views | {len(bc_views)} | - | nosp {bc['nosp']:.4f}, ablation {bc['const']:.4f} | - | unearned check |",
        p_line,
        "",
        f"- Cost above the oracle (share of the AA-SAH cost): {100 * cost_split['gap_to_oracle']:.2f} %, of which "
        f"direction {100 * cost_split['lost_to_direction']:.2f} % and offset {100 * cost_split['lost_to_offset']:.2f} %"
        + (f"; idea 130 on the same views: direction {100 * parent['lost_to_direction']:.2f} %, offset "
           f"{100 * parent['lost_to_offset']:.2f} %." if parent["available"] else "."),
        f"- One native decision ({lat['backend']}, 1 thread, batch 1, fallback used: {lat['fallback_used']}): mean "
        f"**{a['total']['mean_us']:.3f} us** (gated, < 100 us), p50 {a['total']['p50_us']:.3f}, p95 "
        f"{a['total']['p95_us']:.3f}, p99 **{a['total']['p99_us']:.3f}** (gated, < {lat['declared_p99_limit_us']} us); "
        f"A/A p50 ratio {conf['aa_p50_ratio']:.3f}.",
        f"- Of which feature building: p50 {a['feature']['p50_us']:.3f}, p95 {a['feature']['p95_us']:.3f}, p99 "
        f"{a['feature']['p99_us']:.3f} us; network + decode: p50 {a['network']['p50_us']:.3f}, p95 "
        f"{a['network']['p95_us']:.3f}, p99 {a['network']['p99_us']:.3f} us. Timed region: {lat['timed_region']}.",
        f"- Training device: {training['device']} ({training['device_name']}), {training['torch_build']}, "
        f"{training['precision']}; CPU fallback: {training['cpu_fallback']}.",
        "- Network on the CPU (declared in the config): " + "; ".join(w["where"] for w in CFG["cpu_network_work"]) + ".",
        f"- View smoothness (gate wording) is a training term, weight {CFG['network']['lambda_smooth']}: reported, "
        "not gated.",
    ]
    report = _out(ctx) / "baselines_report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines) + "\n")
    return {"report": _rel(ctx, report), "breakdown": _rel(ctx, bpath), "parent_reference": parent}


def stage_verdict(ctx: Context) -> Dict[str, Any]:
    """GateSpec decision on the offset_bins arm."""
    keys = ("nosp_vs_aa_ratio", "nosp_vs_pca_ratio", "inference_latency_us", "inference_latency_p99_us")
    row = {"unit": "run", **{k: ctx.metrics.get(k) for k in keys}}
    if row["nosp_vs_pca_ratio"] is None:
        raise Incomplete("the PCA baseline was not measured; no gate decision")
    if row["inference_latency_us"] is None or row["inference_latency_p99_us"] is None:
        raise Incomplete("the native latency was not measured; no gate decision")
    result = G.GATE_SPEC.evaluate([row])
    nosp_bc = ctx.metrics.get("unearned_nosp_vs_aa")
    const_bc = ctx.metrics.get("unearned_constant_vs_aa")
    unearned = nosp_bc is not None and const_bc is not None and const_bc <= nosp_bc
    passed = result.verdict == "PASS"
    lat = ctx.out.get("latency") or {}
    training = ctx.out.get("training") or {}
    ctx.metrics["pass_unearned"] = 1.0 if (passed and unearned) else 0.0
    if passed and unearned:
        word = (f"UNEARNED PASS: the always-most-common-class ablation is at least as good on the same views "
                f"(ablation {const_bc} <= offset_bins {nosp_bc})")
    elif passed:
        word = f"PASS earned: offset_bins beats the ablation on the same views ({nosp_bc} < {const_bc})"
    elif unearned:
        word = f"FAIL; the ablation is at least as good on the same views (ablation {const_bc} <= offset_bins {nosp_bc})"
    else:
        word = f"FAIL; offset_bins beats the ablation on the same views ({nosp_bc} vs {const_bc})"
    return ctx.decide_gate(
        result, report=ctx.out.get("report"),
        note=(f"{G.DECLARED}; {word}; guard notes (reported only): {ctx.out.get('guard_notes') or 'none'}; "
              f"nosp_vs_aa={row['nosp_vs_aa_ratio']}, nosp_vs_pca={row['nosp_vs_pca_ratio']}, decision mean "
              f"{row['inference_latency_us']} us, p99 {row['inference_latency_p99_us']} us ({lat.get('backend')}, "
              f"fallback used: {lat.get('fallback_used')}; features p50 {ctx.metrics.get('feature_latency_p50_us')} us, "
              f"network p50 {ctx.metrics.get('network_latency_p50_us')} us); gap to the oracle "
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
