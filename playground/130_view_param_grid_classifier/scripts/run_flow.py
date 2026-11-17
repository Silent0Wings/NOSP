"""Idea 130 -- view-parameter GRID classifier (plan: .ignore/implementation/plan_view_param_grid_classifier.md).

Idea 16's view-conditioned predictor, recast as a classifier over the 21 family-3 icosphere normals.
Arm grid_classifier (the gated arm): a 21-way softmax with a per-class offset head. Reported arms:
grid_21x25 (one softmax over the joint 21 x 25 grid), constant_most_common (the ablation), and
regress_snap (idea 16's finished verdict, read as a reference). Idea 16's gate is unchanged (PROPOSED).

Reused by path, never copied: idea 16's oriented_bunny.py (icosphere normals, bunny features, label
targets), family_root (labels and splits), the shared datagen, predict_onnx (CSV v1) and nosp_pred_eval
(every cost is its rebuild + ray trace). The classifier and its training live in grid_classifier_core.py.

Rework 2026-11-16 (owner request): training runs on CUDA (stage train_grid fails loudly without it; device, torch
build and precision are recorded in state.json and the verdict note). The gated inference_latency_us is the native
per-view call (stage latency, cpp/nosp_x130_infer), not Python; the gate itself is unchanged.

  source            pins (idea 16's oriented_bunny.py and verdict) and the evaluator pin; INCOMPLETE while empty
  dataset           S.datagen free_oriented (shared cache, idea 16's parameters)
  pca_dataset       the same views with --families pca (for the PCA baseline)
  split             F.splits_for (interleaved): train / val / test
  geometry_features bunny descriptors, then the 30-d view features of every view (idea 16's encoder)
  train_grid        both networks on the measured labels, cost-aware cross-entropy
  export_onnx       ONNX per arm + provenance under _output only
  guard             network-must-decide on the VALIDATION views, both arms, before any scored or timed stage
  latency           native per-view latency of grid_classifier (nosp_x130_infer: ORT C++ threads 1/2/4 and the AVX2
                    MLP, each checked against ORT); the fastest eligible is picked by p50 and re-timed (A/A)
  predict           test views: the ONNX of each arm -> CSV v1; the most-common-class ablation -> CSV v1
  eval              nosp_pred_eval for every arm and for the PCA best-offset planes
  eval_baselines    AA-SAH, PCA, exhaustive (oracle), each arm, idea 16's reference, the latency report
  verdict           GateSpec on grid_classifier

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""

from __future__ import annotations

import functools
import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, IDEA.parents[1] / "tools" / "training"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import family_root as F  # noqa: E402
import flow_common as fc  # noqa: E402
import grid_classifier_core as G  # noqa: E402  (this idea's classifier, guard, decode and cost summaries)
import native_latency as NL  # noqa: E402  (this idea's weights file, latency statistics and the variant choice)
import stages as S  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "grid_classifier.json").read_text(encoding="utf-8"))
BUNNY = fc.REPO / "external" / "3d" / "bunny.obj.txt"
FAM = F.FREE_ORIENTED
REQUIRED_ETA = float(CFG["required_eta"])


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
        raise Incomplete("not pinned yet (configs/grid_classifier.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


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
    """The stage's own output folder, created before anything is written."""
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


def _scene(ctx: Context):
    """(provenance, camera target, bunny geometry descriptors). The mesh must be the one the dataset
    was made from: same sha256 and the same AABB."""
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


def _python_latency(onnx_path: Path, sample: np.ndarray, iters: int, warmup: int) -> Dict[str, float]:
    """Batch-1 onnxruntime session.run latency from Python (CPU, 1 thread, ORT_ENABLE_ALL). REPORTED ONLY, beside the
    native figure: it includes the Python binding overhead. The provider is checked (no silent fallback)."""
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = 1
    so.inter_op_num_threads = 1
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    sess = ort.InferenceSession(str(onnx_path), so, providers=["CPUExecutionProvider"])
    if sess.get_providers() != ["CPUExecutionProvider"]:
        raise fc.StepFailed(f"onnxruntime gave providers {sess.get_providers()}, asked for CPUExecutionProvider")
    x = {G.INPUT_NAME: np.asarray(sample, dtype=np.float32).reshape(1, -1)}
    for _ in range(warmup):
        sess.run(None, x)
    ts = np.empty(iters)
    for i in range(iters):
        t0 = time.perf_counter_ns()
        sess.run(None, x)
        ts[i] = time.perf_counter_ns() - t0
    return NL.latency_stats(ts)


def _native_latency(ctx: Context, variants: List[str], seed: int, name: str, feats_path: Path, rows: int,
                    dim: int) -> Dict[str, Any]:
    """One nosp_x130_infer pass: (per-label stats, per-label backend / threads, per-label checks, the tool's meta)."""
    lat = CFG["latency"]
    folder = _out(ctx)
    prefix = folder / name
    exe = fc.REPO / lat["tool"]
    cmd = [exe, "--onnx", ctx.root / ctx.out["onnx"][G.ARM_GRID],
           "--weights", ctx.root / ctx.out["mlp_weights"], "--features", feats_path, "--rows", str(rows),
           "--dim", str(dim), "--variants", ",".join(variants), "--iters", str(int(lat["iters"])),
           "--warmup", str(int(lat["warmup"])), "--rounds", str(int(lat["rounds"])), "--seed", str(int(seed)),
           "--tol", repr(float(lat["check_tol"])), "--out", prefix]
    if int(lat["pin_core"]) >= 0:
        cmd += ["--pin-core", str(int(lat["pin_core"]))]
    fc.run(cmd, log=folder / f"{name}.log")
    calls = NL.read_calls_csv(Path(f"{prefix}_calls.csv"))
    return {"stats": {label: NL.latency_stats(rec["ns"]) for label, rec in calls.items()},
            "meta": {label: {"backend": rec["backend"], "threads": rec["threads"]} for label, rec in calls.items()},
            "checks": NL.read_check_csv(Path(f"{prefix}_check.csv")),
            "tool": json.loads(Path(f"{prefix}_meta.json").read_text(encoding="utf-8")),
            "calls_csv": _rel(ctx, f"{prefix}_calls.csv")}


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


# ---------------------------------------------------------------------------
# stages
# ---------------------------------------------------------------------------

def stage_source(ctx: Context) -> Dict[str, Any]:
    """Pins of the reused files and the evaluator's pin. Nothing is computed here."""
    _pin_check(dict(CFG["pins"]))
    tool = fc.REPO / CFG["tool"]
    if not tool.is_file():
        raise Incomplete(f"{CFG['tool']} is not built (owner: measured-prediction-evaluator)")
    if not CFG["tool_sha256"]:
        raise Incomplete(f"configs/grid_classifier.json tool_sha256 is empty; pin {CFG['tool']} "
                         f"({fc.sha256_file(tool)})")
    if fc.sha256_file(tool) != CFG["tool_sha256"]:
        raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(tool)}, pinned {CFG['tool_sha256']}")
    lat = CFG["latency"]
    latency_tool = fc.REPO / lat["tool"]
    if not latency_tool.is_file():
        raise Incomplete(f"{lat['tool']} is not built (playground/130_view_param_grid_classifier/cpp/build_tool.bat)")
    if not lat["tool_sha256"]:
        raise Incomplete(f"configs/grid_classifier.json latency.tool_sha256 is empty; pin {lat['tool']} "
                         f"({fc.sha256_file(latency_tool)})")
    if fc.sha256_file(latency_tool) != lat["tool_sha256"]:
        raise fc.StepFailed(f"{lat['tool']} is {fc.sha256_file(latency_tool)}, pinned {lat['tool_sha256']}")
    NL.parse_variants(lat["variants"])
    return {"tool": CFG["tool"], "latency_tool": lat["tool"], "pins_checked": len(CFG["pins"]) + 2}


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
    """Idea 16's split strategy (F.splits_for), restricted to views with a valid family oracle."""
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
def stage_train_grid(ctx: Context) -> Dict[str, Any]:
    """Both networks, trained on the measured labels of the training views. Cost-aware: the
    cross-entropy is weighted by each view's SAH cost, and an expected-regret term reads each class's
    measured cost (the cheapest offset of every normal, or every normal x offset for the joint arm)."""
    try:
        import torch
    except ImportError:
        raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
    tcfg = CFG["train"]
    try:
        NL.check_cuda(torch.cuda.is_available(), torch.__version__, tcfg["device"])   # GPU only, no CPU fallback
    except RuntimeError as exc:
        raise fc.StepFailed(str(exc)) from exc
    lab = _labels(ctx)
    split = _split(ctx)
    feats = np.load(ctx.root / ctx.out["features"])
    K = int(CFG["offset_count"])
    if lab.offset_count != K:
        raise fc.StepFailed(f"labels have {lab.offset_count} offsets, config says {K}")
    N = len(lab.records)
    sah = np.asarray(lab.records["sahCost"], dtype=np.float64)
    valid = np.flatnonzero(lab.valid)
    per_normal = G.per_normal_costs(lab.costs[valid], K)
    reg_grid = np.zeros((N, G.NORMALS))
    reg_grid[valid] = G.regret_matrix(per_normal, sah[valid])
    reg_joint = np.zeros((N, G.NORMALS * K))
    reg_joint[valid] = G.regret_matrix(lab.costs[valid], sah[valid])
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
    bf16_decisions: Dict[str, str] = {}

    def train(arm, cls_target, reg, precision):
        return G.train_grid_net(
            arm, feats, cls_target, lab.t, reg, weight, split["train"], split["val"], pair_of,
            offset_count=K, seed=seed, epochs=int(ctx.p["epochs"]), hidden=int(net["hidden"]),
            batch=int(net["batch"]), lr=float(net["learning_rate"]),
            lambda_cost=float(net["lambda_cost"]), lambda_offset=float(net["lambda_offset"]),
            lambda_smooth=float(net["lambda_smooth"]), device=str(tcfg["device"]), precision=precision)

    for arm, cls_target, reg in ((G.ARM_GRID, lab.normal, reg_grid), (G.ARM_JOINT, lab.best_index, reg_joint)):
        model, summary = train(arm, cls_target, reg, str(tcfg["precision"]))
        if bool(tcfg["bf16_trial"]) and tcfg["precision"] == "fp32":
            # BF16 is kept only when it keeps the validation quality, measured on the same seed and views.
            model_b, summary_b = train(arm, cls_target, reg, "bf16")
            keep, why = NL.keep_bf16(summary, summary_b, max_top1_drop=float(tcfg["bf16_max_top1_drop"]),
                                     max_val_loss_rise=float(tcfg["bf16_max_val_loss_rise"]))
            bf16_decisions[arm] = ("kept: " if keep else "not kept: ") + why
            summary["bf16_trial"] = {"kept": keep, "reason": why,
                                     **{k: summary_b.get(k) for k in ("val_top1", "best_val_loss", "train_seconds")}}
            if keep:
                model, summary = model_b, {**summary_b, "bf16_trial": summary["bf16_trial"]}
        ckpt = folder / f"{arm}_model.pt"
        torch.save({k: v.detach().cpu() for k, v in model.state_dict().items()}, ckpt)
        (folder / f"{arm}_train_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        ckpts[arm] = _rel(ctx, ckpt)
        summaries[arm] = {k: v for k, v in summary.items() if k != "history"}
        ctx.metrics[f"val_top1_{arm}"] = round(float(summary["val_top1"]), 4)
        ctx.metrics[f"train_seconds_{arm}"] = float(summary["train_seconds"])
    first = summaries[G.ARM_GRID]
    training = {"device": first["device"], "device_name": first["device_name"], "torch_build": first["torch_build"],
                "cudnn": first["cudnn"], "precision": first["precision"], "deterministic": first["deterministic"],
                "bf16_trial": bf16_decisions or "off"}
    print(f"  training: {training['device']} ({training['device_name']}), torch {training['torch_build']}, "
          f"{training['precision']}")
    return {"checkpoints": ckpts, "seed": seed, "train_summary": summaries, "training": training}


@guarded
def stage_export_onnx(ctx: Context) -> Dict[str, Any]:
    """ONNX under _output only (assets/neural/ is not touched), stamped with the dataset provenance."""
    import torch
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    feats_dim = int(np.load(ctx.root / ctx.out["features"], mmap_mode="r").shape[1])
    K = int(CFG["offset_count"])
    net = CFG["network"]
    folder = _out(ctx)
    onnx_rel: Dict[str, str] = {}
    weights_rel = None
    for arm, ckpt_rel in ctx.out["checkpoints"].items():
        ckpt = ctx.root / ckpt_rel
        model = G.build_grid_net(arm, in_dim=feats_dim, hidden=int(net["hidden"]), offset_count=K)
        model.load_state_dict(torch.load(ckpt, map_location="cpu"))
        path = folder / f"{arm}.onnx"
        G.export_grid_onnx(model, arm, feats_dim, path)
        stamp_onnx(path, provenance_for_dataset(Path(ctx.out["dataset"]), ckpt))
        onnx_rel[arm] = _rel(ctx, path)
        ctx.metrics[f"onnx_size_bytes_{arm}"] = path.stat().st_size
        if arm == G.ARM_GRID:
            # The AVX2 MLP's weights (X130MLP1): the same FP32 state dict, checked against the ONNX on the validation
            # views in ONE batched call before the native tool may use it.
            import predict_onnx as po
            wpath = folder / f"{arm}.x130w"
            NL.write_weights({k: v.numpy() for k, v in model.state_dict().items()}, wpath, t_lo=G.T_LO, t_hi=G.T_HI)
            feats = np.load(ctx.root / ctx.out["features"])
            val = np.asarray(_split(ctx)["val"], dtype=np.int64)
            outputs = po.run_onnx(path, {G.INPUT_NAME: feats[val]})
            logits, offset = NL.mlp_forward(NL.read_weights(wpath), feats[val])
            diff = max(NL.max_abs_diff(logits, outputs["class_logits"]), NL.max_abs_diff(offset, outputs["offset"]))
            ctx.metrics["weights_file_vs_onnx_max_abs"] = diff
            if diff > float(CFG["latency"]["check_tol"]):
                raise fc.StepFailed(f"{wpath.name} differs from {path.name} by {diff:.3g} on the validation views "
                                    f"(tolerance {CFG['latency']['check_tol']})")
            weights_rel = _rel(ctx, wpath)
    if weights_rel is None:
        raise fc.StepFailed(f"no {G.ARM_GRID} checkpoint; nothing for the native latency tool")
    return {"onnx": onnx_rel, "mlp_weights": weights_rel}


@guarded
def stage_guard(ctx: Context) -> Dict[str, Any]:
    """Network-must-decide on the VALIDATION views, before any scored or timed stage. Every arm is
    checked and written to guard_report.json. REPORTED ONLY (owner 2026-11-15): a failure does not stop
    the run; the always-most-common-class ablation decides whether a PASS is earned (stage_verdict)."""
    import predict_onnx as po
    lab = _labels(ctx)
    split = _split(ctx)
    feats = np.load(ctx.root / ctx.out["features"])
    val = np.asarray(split["val"], dtype=np.int64)
    K = int(CFG["offset_count"])
    report: Dict[str, Any] = {}
    problems: List[str] = []
    for arm in (G.ARM_GRID, G.ARM_JOINT):
        outputs = po.run_onnx(ctx.root / ctx.out["onnx"][arm], {G.INPUT_NAME: feats[val]})
        if arm == G.ARM_GRID:
            pred = np.argmax(outputs["class_logits"], axis=1)
            truth_all, classes = lab.normal, G.NORMALS
        else:
            pred = np.argmax(outputs["joint_logits"], axis=1)
            truth_all, classes = lab.best_index, G.NORMALS * K
        train = np.asarray(split["train"], dtype=np.int64)
        most = G.most_common_class(truth_all[train], classes)
        reasons = G.network_problems(pred, truth_all[val], most, classes=classes,
                                     share_max=float(CFG["guard_share_max"]))
        report[arm] = {"val_views": int(len(val)), "distinct_classes": int(np.unique(pred).size),
                       "top1": float(np.mean(pred == truth_all[val])), "most_common_class": most,
                       "most_common_top1": float(np.mean(truth_all[val] == most)), "problems": reasons}
        problems += [f"{arm}: {r}" for r in reasons]
    path = _out(ctx) / "guard_report.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    # Owner 2026-11-15: one normal can be the right answer from every view of a mesh, so a network that picks one
    # class is not stopped. The guard is reported only; the always-most-common-class ablation decides whether a PASS
    # is earned (stage_verdict).
    print(f"  guard (reported only): {len(report)} arms on {len(val)} validation views, {len(problems)} note(s)")
    return {"guard_report": _rel(ctx, path), "guard_notes": problems}


@guarded
def stage_latency(ctx: Context) -> Dict[str, Any]:
    """The gate's inference latency, on the native per-view path (rework 2026-11-16, owner request).

    Selection pass: nosp_x130_infer times every configured variant (ONNX Runtime C++ at 1 / 2 / 4 intra-op threads,
    the AVX2 MLP), one call per view at batch 1 over the held-out features, after checking each variant's outputs
    against a reference ORT session on every held-out row. The fastest eligible variant by p50 is picked
    (NL.pick_variant) and logged. Confirmation pass: that variant alone, twice (two sessions, the A/A control), with
    another seed; the first run's mean is the gated inference_latency_us (the statistic the gate always used), p50 /
    p95 / p99 and the A/A ratio are reported. The Python onnxruntime figure is reported beside it."""
    lat = CFG["latency"]
    split = _split(ctx)
    feats = np.load(ctx.root / ctx.out["features"])
    test = np.asarray(split["test"], dtype=np.int64)
    folder = _out(ctx)
    feats_path = folder / "test_features.f32"
    rows, dim = NL.write_features_f32(feats[test], feats_path)
    tol = float(lat["check_tol"])

    sel = _native_latency(ctx, list(lat["variants"]), int(lat["seed"]), "select", feats_path, rows, dim)
    try:
        pick = NL.pick_variant(sel["stats"], sel["meta"], sel["checks"], rows, tol)
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc
    print(f"  latency selection: {pick['variant']} picked by p50 among "
          + ", ".join(f"{k} {v['p50_us']:.2f} us" for k, v in sel["stats"].items()))

    conf = _native_latency(ctx, [pick["variant"], pick["variant"]], int(lat["confirm_seed"]), "confirm",
                           feats_path, rows, dim)
    labels = [f"{pick['variant']}#0", f"{pick['variant']}#1"]
    for label in labels:
        ok, why = NL.variant_eligible(conf["checks"].get(label), rows, tol)
        if not ok:
            raise fc.StepFailed(f"confirmation run {label}: {why}")
    a, b = conf["stats"][labels[0]], conf["stats"][labels[1]]
    aa = NL.aa_ratio(a, b)
    py = _python_latency(ctx.root / ctx.out["onnx"][G.ARM_GRID], feats[test[0]],
                         iters=int(CFG["latency_iters"]), warmup=int(CFG["latency_warmup"]))

    backend = pick["backend"]
    record = {
        "picked": pick["variant"], "backend": "onnxruntime C++" if backend == "ort" else "hand-written AVX2 MLP",
        "threads": pick["threads"], "inter_op_threads": 1 if backend == "ort" else None,
        "provider": "CPUExecutionProvider" if backend == "ort" else "none (native C++)",
        "precision": "fp32", "batch": 1, "ort_version": conf["tool"].get("ort_version"),
        "graph_optimization": conf["tool"].get("graph_optimization"), "spinning": conf["tool"].get("spinning"),
        "io": conf["tool"].get("io"), "ftz_daz": conf["tool"].get("ftz_daz"), "pin_core": conf["tool"].get("pin_core"),
        "timed_region": conf["tool"].get("timed_region"),
        "selection": {k: {**sel["stats"][k], **sel["checks"].get(k, {}), "eligible": pick["reasons"][k]}
                      for k in sel["stats"]},
        "confirm": {"a": a, "b": b, "aa_p50_ratio": aa},
        "python_onnxruntime_1_thread": py,
        "calls_csv": {"select": sel["calls_csv"], "confirm": conf["calls_csv"]},
    }
    report = folder / "latency_report.json"
    report.write_text(json.dumps(record, indent=2), encoding="utf-8")
    ctx.metrics.update(
        inference_latency_us=round(a["mean_us"], 3), inference_latency_p50_us=round(a["p50_us"], 3),
        inference_latency_p95_us=round(a["p95_us"], 3), inference_latency_p99_us=round(a["p99_us"], 3),
        inference_latency_aa_p50_ratio=round(aa, 4), inference_threads=float(pick["threads"]),
        inference_backend_avx2=1.0 if backend == "avx2" else 0.0,
        inference_latency_python_mean_us=round(py["mean_us"], 3),
        inference_latency_python_p50_us=round(py["p50_us"], 3))
    for label, st in sel["stats"].items():
        ctx.metrics[f"latency_select_p50_us_{label.split('#')[0].replace(':', '_t')}"] = round(st["p50_us"], 3)
    return {"latency": {k: v for k, v in record.items() if k not in ("selection",)}, "latency_report": _rel(ctx, report)}


@guarded
def stage_predict(ctx: Context) -> Dict[str, Any]:
    """Held-out (test) views: the ONNX of each arm -> CSV v1; the always-most-common-class ablation -> CSV v1."""
    import predict_onnx as po
    lab = _labels(ctx)
    split = _split(ctx)
    feats = np.load(ctx.root / ctx.out["features"])
    test = [int(v) for v in split["test"]]
    K = int(CFG["offset_count"])
    folder = _out(ctx)
    dataset = Path(ctx.out["dataset"])
    csvs: Dict[str, str] = {}
    provenance: List[Dict[str, Any]] = []
    decoders = {G.ARM_GRID: G.decode_grid_rows,
                G.ARM_JOINT: functools.partial(G.decode_joint_rows, offset_count=K)}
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


@guarded
def stage_eval_baselines(ctx: Context) -> Dict[str, Any]:
    """AA-SAH, PCA, the exhaustive oracle, each arm, idea 16's reference, and the latency of the gated arm."""
    test = [int(v) for v in _split(ctx)["test"]]
    tables = {arm: G.read_views_csv(ctx.root / rel) for arm, rel in ctx.out["views"].items()}
    grid, joint, const, pca = (tables[G.ARM_GRID], tables[G.ARM_JOINT], tables[G.ARM_CONST], tables["pca"])
    # The gated set: held-out views that the grid_classifier and PCA planes both score non-degenerate.
    gated = G.common_views(test, [grid, pca])
    if not gated:
        raise Incomplete("no held-out view has a non-degenerate grid_classifier plane and PCA plane")
    # Reported arms: the gated set intersected with each arm's own non-degenerate views (own AA sum).
    joint_views = G.common_views(gated, [joint])
    const_views = G.common_views(gated, [const])
    # The unearned comparison: views where the grid_classifier and the ablation both score non-degenerate.
    gc_views = G.common_views(test, [grid, const])
    if not joint_views or not const_views or not gc_views:
        raise Incomplete("an arm has no non-degenerate held-out view to compare on")

    def column(table, views, name):
        return np.array([table[v][name] for v in views], dtype=np.float64)

    costs = {"nosp": column(grid, gated, "pred_cost"), "aa_sah": column(grid, gated, "sah_cost_dataset"),
             "exhaustive": column(grid, gated, "opt_cost"), "pca": column(pca, gated, "pred_cost")}
    r_aa = G.ratio_table(costs, "aa_sah")
    r_pca = G.ratio_table(costs, "pca")
    means = G.regret_summary(costs)
    joint_ratio = G.ratio_table({"joint": column(joint, joint_views, "pred_cost"),
                                 "aa": column(joint, joint_views, "sah_cost_dataset")}, "aa")["joint"]
    const_ratio = G.ratio_table({"const": column(const, const_views, "pred_cost"),
                                 "aa": column(const, const_views, "sah_cost_dataset")}, "aa")["const"]
    gc = G.ratio_table({"nosp": column(grid, gc_views, "pred_cost"), "const": column(const, gc_views, "pred_cost"),
                        "aa": column(grid, gc_views, "sah_cost_dataset")}, "aa")

    lat = ctx.out["latency"]          # stage latency: the native per-view figure (gated) and the Python one
    conf, py = lat["confirm"], lat["python_onnxruntime_1_thread"]
    training = ctx.out["training"]

    # Idea 16's finished verdict: a reported reference only, not pinned; its sha256 is recorded instead.
    reference, reference_sha = None, None
    ref_path = fc.REPO / CFG["reference"]["regress_snap_verdict"]
    if ref_path.is_file():
        reference_sha = fc.sha256_file(ref_path)
        reference = json.loads(ref_path.read_text(encoding="utf-8")).get("key_metrics", {}).get("nosp_vs_aa_ratio")

    ctx.metrics.update(
        views_test=len(test), views_scored=len(gated),
        views_grid_21x25=len(joint_views), views_constant_most_common=len(const_views),
        views_grid_and_constant=len(gc_views),
        mean_cost_aa_sah=round(means["aa_sah"], 3), mean_cost_pca=round(means["pca"], 3),
        mean_cost_exhaustive=round(means["exhaustive"], 3), mean_cost_nosp=round(means["nosp"], 3),
        nosp_vs_aa_ratio=round(r_aa["nosp"], 4), nosp_vs_pca_ratio=round(r_pca["nosp"], 4),
        exhaustive_vs_aa_ratio=round(r_aa["exhaustive"], 4),
        grid_21x25_vs_aa_ratio=round(joint_ratio, 4),
        constant_most_common_vs_aa_ratio=round(const_ratio, 4),
        unearned_nosp_vs_aa_gc=round(gc["nosp"], 4), unearned_constant_vs_aa_gc=round(gc["const"], 4))

    lines = [
        "# Idea 130: view-parameter grid classifier, baselines (bunny, measured)", "",
        f"Gated set: {len(gated)} of {len(test)} held-out views (grid_classifier and PCA both non-degenerate). "
        "Every cost is nosp_pred_eval's rebuild + ray trace.",
        "",
        "| Arm | Views | Mean traversal cost | cost / AA-SAH (own views) | cost / PCA | role |",
        "|---|---:|---:|---:|---:|---|",
        f"| AA-SAH (tool SAH baseline) | {len(gated)} | {means['aa_sah']:.3f} | 1.0000 | {means['aa_sah'] / means['pca']:.4f} | baseline |",
        f"| PCA family (best offset per view) | {len(gated)} | {means['pca']:.3f} | {means['pca'] / means['aa_sah']:.4f} | 1.0000 | baseline |",
        f"| Exhaustive family-3 search (oracle) | {len(gated)} | {means['exhaustive']:.3f} | {r_aa['exhaustive']:.4f} | {means['exhaustive'] / means['pca']:.4f} | reported |",
        f"| **grid_classifier (21-way + per-class offset)** | {len(gated)} | **{means['nosp']:.3f}** | **{r_aa['nosp']:.4f}** | **{r_pca['nosp']:.4f}** | gated |",
        f"| grid_21x25 (joint 21 x {CFG['offset_count']} grid) | {len(joint_views)} | - | {joint_ratio:.4f} | - | reported |",
        f"| always most common class (ablation) | {len(const_views)} | - | {const_ratio:.4f} | - | reported |",
        f"| grid_classifier vs ablation on the same views | {len(gc_views)} | - | nosp {gc['nosp']:.4f}, ablation {gc['const']:.4f} | - | unearned check |",
        f"| regress_snap (idea 16, its finished run; sha256 {reference_sha or 'not available'}) | - | - | {reference if reference is not None else 'not available'} | - | reference |",
        "",
        f"- Inference latency of grid_classifier, native per-view call ({lat['backend']}, {lat['threads']} thread(s), "
        f"provider {lat['provider']}, {lat['precision']}, batch 1, picked by p50 in stage latency): mean "
        f"**{conf['a']['mean_us']:.3f} us** (gated, < 100 us), p50 {conf['a']['p50_us']:.3f}, p95 "
        f"{conf['a']['p95_us']:.3f}, p99 {conf['a']['p99_us']:.3f}; A/A p50 ratio {conf['aa_p50_ratio']:.3f}. "
        f"Timed region: {lat['timed_region']}.",
        f"- Reported beside it: onnxruntime from Python (1 thread, batch 1, includes the binding overhead): mean "
        f"{py['mean_us']:.2f} us, p50 {py['p50_us']:.2f}, p95 {py['p95_us']:.2f}, p99 {py['p99_us']:.2f}. Batched "
        f"offline scoring (guard, predict) uses one batched onnxruntime call.",
        f"- Training device: {training['device']} ({training['device_name']}), torch {training['torch_build']}, "
        f"{training['precision']}; {training['deterministic']}; BF16 trial: {training['bf16_trial']}.",
        "- The class is the argmax of the normal head; the reported offset is that class's own head.",
        f"- View smoothness (gate wording) is a training term: L2 between neighbour class distributions, "
        f"weight {CFG['network']['lambda_smooth']} (config). It is a training property, reported, not gated.",
    ]
    report = _out(ctx) / "baselines_report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines) + "\n")
    return {"report": _rel(ctx, report), "regress_snap_reference": reference,
            "regress_snap_verdict_sha256": reference_sha}


def stage_verdict(ctx: Context) -> Dict[str, Any]:
    """GateSpec decision on the grid_classifier arm."""
    keys = ("nosp_vs_aa_ratio", "nosp_vs_pca_ratio", "inference_latency_us")
    row = {"unit": "run", **{k: ctx.metrics.get(k) for k in keys}}
    if row["nosp_vs_pca_ratio"] is None:
        raise Incomplete("the PCA baseline was not measured; no gate decision")
    result = G.GATE_SPEC.evaluate([row])
    nosp_gc = ctx.metrics.get("unearned_nosp_vs_aa_gc")
    const_gc = ctx.metrics.get("unearned_constant_vs_aa_gc")
    # The ablation is at least as good as the model on the views both score: the model has not earned a PASS.
    unearned = nosp_gc is not None and const_gc is not None and const_gc <= nosp_gc
    passed = result.verdict == "PASS"
    lat = ctx.out.get("latency") or {}
    conf = (lat.get("confirm") or {}).get("a") or {}
    py = lat.get("python_onnxruntime_1_thread") or {}
    training = ctx.out.get("training") or {}
    ctx.metrics["pass_unearned"] = 1.0 if (passed and unearned) else 0.0
    if passed and unearned:
        word = (f"UNEARNED PASS: the always-most-common-class ablation is at least as good on the same views "
                f"(ablation {const_gc} <= grid_classifier {nosp_gc})")
    elif passed:
        word = (f"PASS earned: the grid_classifier beats the ablation on the same views "
                f"(grid_classifier {nosp_gc} < ablation {const_gc})")
    elif unearned:
        word = (f"FAIL; the ablation is at least as good on the same views (ablation {const_gc} <= "
                f"grid_classifier {nosp_gc})")
    else:
        word = f"FAIL; the grid_classifier beats the ablation on the same views ({nosp_gc} vs {const_gc})"
    return ctx.decide_gate(
        result, report=ctx.out.get("report"),
        note=(f"{G.DECLARED}; {word}; guard notes (reported only): {ctx.out.get('guard_notes') or 'none'}; "
              f"nosp_vs_aa={row['nosp_vs_aa_ratio']}, nosp_vs_pca={row['nosp_vs_pca_ratio']}, "
              f"latency_us={row['inference_latency_us']} (native {lat.get('picked')}, {lat.get('threads')} thread(s), "
              f"{lat.get('provider')}, {lat.get('precision')}, p50/p95/p99 {conf.get('p50_us')}/{conf.get('p95_us')}/"
              f"{conf.get('p99_us')} us; Python ORT mean {py.get('mean_us')} us, reported); trained on "
              f"{training.get('device')} ({training.get('device_name')}), torch {training.get('torch_build')}, "
              f"{training.get('precision')}; view smoothness is a training term "
              f"(lambda_smooth={CFG['network']['lambda_smooth']}), reported, not gated"))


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
        Stage("source", stage_source, "pins of the reused files and the evaluator, read"),
        S.datagen(families=FAM.name),
        stage_pca_dataset(),
        Stage("split", stage_split, "train / val / test (idea 16's interleaved split)"),
        Stage("geometry_features", stage_geometry_features, "bunny descriptors and the 30-d view features"),
        Stage("train_grid", stage_train_grid, "grid_classifier and grid_21x25 on the measured labels"),
        Stage("export_onnx", stage_export_onnx, "ONNX + provenance + the AVX2 MLP weights under _output"),
        Stage("guard", stage_guard, "network-must-decide on the validation views, before any scored step"),
        Stage("latency", stage_latency, "native per-view latency: ORT C++ threads / AVX2 MLP, picked by p50, A/A"),
        Stage("predict", stage_predict, "test views: the ONNX of each arm, and the most-common-class ablation"),
        Stage("eval", stage_eval, "nosp_pred_eval for every arm and for the PCA planes"),
        Stage("eval_baselines", stage_eval_baselines, "AA-SAH / PCA / exhaustive / arms + reference + latency"),
        Stage("verdict", stage_verdict, "GateSpec decision on grid_classifier"),
    ],
)


if __name__ == "__main__":
    PIPE.main()
