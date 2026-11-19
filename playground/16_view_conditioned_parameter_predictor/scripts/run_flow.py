"""Idea 16 -- View-Conditioned Parameter Predictor flow, rebuilt on the bunny
(five-baseline-benchmark; PLAYGROUND_RULES.md rule 9).

  dataset            nosp_datagen --families free_oriented (shared cache): 6000 bunny views x
                     525 family-3 candidates, planes built and rays traced in C++ (PATH.nospfam)
  pca_dataset        the same views with --families pca (shared cache), for the PCA baseline
  geometry_features  bunny vertex descriptors (centroid, extents, covariance, PCA axis)
  train_proposal     ViewConditionedParameterMLP on the .nospfam best (normal, t) labels
  export_onnx        ONNX + provenance stamp under _output only (NOT assets/neural/)
  predict            the exported ONNX on held-out views; the normal is snapped to the nearest
                     of the 21 family-3 icosphere normals (sign-symmetric), t is kept
  eval               nosp_pred_eval: rebuild + trace of the model's own planes
  eval_baselines     AA-SAH, exhaustive, PCA, (median: not implemented), NOSP, latency
  verdict            GateSpec

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""

from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
_training = IDEA.parents[1] / "tools" / "training"
for p in (str(_shared), str(_training), str(IDEA / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import family_root as F  # noqa: E402
import flow_common as fc  # noqa: E402
import oriented_bunny as OB  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import RUN_UNIT, Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

FAM = F.FREE_ORIENTED
INPUT_NAME = "input_features"
ONNX_NAME = "nosp_view_param_predictor.onnx"
BUNNY = fc.REPO / "external" / "3d" / "bunny.obj.txt"
REQUIRED_ETA = 0.85   # only labels nosp_pred_eval's own pass flag; this gate does not read it
MEDIAN_REASON = ("not implemented: the median baseline is a family-1 (view-depth) plane at the "
                 "median primitive depth; a measured row needs the collector's camera depth "
                 "interval and per-view triangle depths, which are C++ geometry (re-implementing "
                 "ComputeViewDepthInterval in Python is more than ~40 lines and a mismatch would "
                 "silently price the wrong plane). Needs a median mode in nosp_pred_eval.")


GATE_DESCRIPTION = (
    "NOSP-oriented beats AA-SAH and PCA (pooled cost ratio <= 1.00) on the bunny, with the "
    "predicted normal snapped to the 21 family-3 icosphere normals; inference latency < 0.1 ms; "
    "and view-smoothness regularized."
)

GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("nosp_vs_aa_ratio", "<=", 1.0),
              Criterion("nosp_vs_pca_ratio", "<=", 1.0),
              Criterion("inference_latency_us", "<", 100.0)),
    quantifier_phrase="NOSP-oriented beats AA-SAH and PCA",
    min_units=1, model_scored=True, min_seeds_full=1,
    baseline="AA-SAH (the tool's SAH cost) and the PCA family (3 principal axes x 25 offsets, "
             "best offset per view) on the same held-out views",
    notes="nosp_vs_aa_ratio = sum(model cost) / sum(SAH cost), nosp_vs_pca_ratio = sum(model "
          "cost) / sum(PCA cost), both over the held-out views where the model plane and the PCA "
          "oracle are non-degenerate; every cost is nosp_pred_eval's rebuild + ray trace")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _labels(ctx: Context, key: str = "dataset", fam=FAM) -> F.Labels:
    try:
        return F.load_labels(Path(ctx.out[key]), fam)
    except F.LabelError as exc:
        raise Incomplete(f"no family-{fam.id} labels: {exc}")


def _scene(ctx: Context):
    """(provenance, camera target, bunny geometry descriptors). The mesh must be the one
    the dataset was made from: same sha256 and same AABB."""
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


def _features(ctx: Context, records: np.ndarray) -> np.ndarray:
    _, target, geom = _scene(ctx)
    return OB.view_features(records, target, geom)


def _split_indices(ctx: Context) -> Dict[str, List[int]]:
    return json.loads(Path(ctx.out["split_indices"]).read_text(encoding="utf-8"))


def _views_csv(path: str) -> Dict[int, Dict[str, float]]:
    with open(path, newline="", encoding="utf-8") as f:
        return {int(r["view_id"]): {k: float(v) for k, v in r.items()} for r in csv.DictReader(f)}


# ---------------------------------------------------------------------------
# Pipeline Stages
# ---------------------------------------------------------------------------

def stage_pca_dataset() -> Stage:
    """The same views collected with --families pca (shared cache; idea 05 uses it too)."""
    inner = S.datagen("pca_dataset", families="pca")

    def fn(ctx: Context):
        # --dataset overrides the FREE-ORIENTED file only; the PCA file comes from the cache
        # (a parameter mismatch is caught by the pose comparison in eval_baselines).
        saved, ctx.dataset_override = ctx.dataset_override, None
        try:
            out = inner.fn(ctx)
        finally:
            ctx.dataset_override = saved
        return {"dataset_pca": out["dataset"]}
    return Stage("pca_dataset", fn, "same bunny views with the PCA family (for the PCA baseline)")


def stage_geometry_features(ctx: Context) -> Dict[str, Any]:
    """Bunny covariance, bounding-box extents and dominant PCA axis (model inputs)."""
    _, target, geom = _scene(ctx)
    desc_file = ctx.stage_dir / "geometry_descriptors.json"
    desc_file.write_text(json.dumps({**geom.to_dict(), "camera_target": target.tolist()}, indent=2),
                         encoding="utf-8")
    ctx.metrics["pca_lambda_max"] = round(geom.lambda_max, 6)
    ctx.metrics["pca_lambda_2"] = round(geom.lambda_2, 6)
    return {"geometry_file": str(desc_file), "pca_axis": geom.pca_axis.tolist(),
            "lambda_max": geom.lambda_max, "lambda_2": geom.lambda_2,
            "bunny_vertices": geom.primitive_count}


def stage_train_proposal(ctx: Context) -> Dict[str, Any]:
    """Supervised imitation of the measured family-3 best (normal, t) per view."""
    try:
        import torch
    except ImportError:
        raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
    from dataset_preprocessor import compute_norm_stats, compute_radii, compute_unit_directions, detect_shells

    p = ctx.p
    if len(p["seeds"]) != 1:
        raise fc.StepFailed("idea 16 gates one run; seeds must hold exactly one seed")
    seed = int(p["seeds"][0])
    lab = _labels(ctx)
    split = F.splits_for(lab, p["split"])
    split_file = ctx.stage_dir / "split_indices.json"
    split_file.write_text(json.dumps(split), encoding="utf-8")

    normals = OB.icosphere_normals()
    if len(normals) != FAM.normals:
        raise fc.StepFailed(f"icosphere replica has {len(normals)} normals, family 3 has {FAM.normals}")
    targets = OB.oriented_targets(lab, normals)
    feats = _features(ctx, lab.records)

    stats = compute_norm_stats(lab.records)
    shell = detect_shells(compute_radii(lab.records, stats))
    dirs = compute_unit_directions(lab.records, stats)
    train_idx = np.asarray(split["train"], dtype=np.int64)
    pair_of = np.arange(len(lab.records), dtype=np.int64)
    pair_of[train_idx] = OB.neighbour_pairs(dirs, shell, train_idx)

    model, summary = OB.train_proposal(feats, targets, train_idx, split["val"], pair_of,
                                       seed=seed, epochs=int(p["epochs"]))
    ckpt = ctx.stage_dir / "proposal_model.pt"
    torch.save(model.state_dict(), ckpt)
    (ctx.stage_dir / "train_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for k in ("final_train_loss", "best_val_loss", "val_snapped_normal_acc", "val_offset_mae"):
        if summary.get(k) is not None:
            ctx.metrics[k] = round(float(summary[k]), 4)
    return {"checkpoint": str(ckpt), "split_indices": str(split_file), "seed": seed,
            "final_train_loss": summary["final_train_loss"], "best_val_loss": summary["best_val_loss"]}


def stage_export_onnx(ctx: Context) -> Dict[str, Any]:
    """Export under _output only: assets/neural/nosp_view_param_predictor.onnx feeds the C++
    ViewParameterPredictor parity tests and stays untouched."""
    import torch
    import view_parameter_predictor as vpp
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    ckpt = Path(ctx.out["checkpoint"])
    model = vpp.ViewConditionedParameterMLP()
    model.load_state_dict(torch.load(ckpt, map_location="cpu"))
    model.eval()
    onnx_path = ctx.stage_dir / ONNX_NAME
    vpp.export_to_onnx(model, onnx_path)
    stamp_onnx(onnx_path, provenance_for_dataset(Path(ctx.out["dataset"]), ckpt))
    ctx.metrics["onnx_size_bytes"] = onnx_path.stat().st_size
    return {"onnx_path": str(onnx_path), "onnx_size_bytes": onnx_path.stat().st_size,
            "onnx_exports": {ctx.p["split"]: [{"seed": ctx.out["seed"], "onnx": str(onnx_path)}]}}


def stage_predict() -> Stage:
    normals = OB.icosphere_normals()

    def encode(ctx: Context, split: str, export: dict):
        test = np.asarray(_split_indices(ctx)["test"], dtype=np.int64)
        lab = _labels(ctx)
        return {INPUT_NAME: _features(ctx, lab.records[test])}, [int(v) for v in test]

    def decode(outputs, view_ids):
        return OB.decode_rows(outputs, view_ids, normals)

    def fn(ctx: Context):
        # The split name is a parameter, so the shared stage is built when the flow runs.
        return S.onnx_predictions("root", [ctx.p["split"]], encode, decode).fn(ctx)
    return Stage("predict", fn, "run the exported ONNX on held-out views, snap the normal -> CSV v1 (family 3)")


def stage_eval() -> Stage:
    def fn(ctx: Context):
        return S.measured_eval(REQUIRED_ETA, label_key="dataset").fn(ctx)
    return Stage("eval", fn, "nosp_pred_eval: rebuild + trace of the model's own planes")


def _score_pca(ctx: Context, lab: F.Labels, test: List[int]) -> Dict[int, Dict[str, float]]:
    """PCA baseline: the PCA family's best (axis, offset) per view, each plane rebuilt and
    traced by nosp_pred_eval on the PCA dataset. Generous to PCA (its offset is the oracle
    over 25 grid offsets), so beating it is conservative."""
    import predict_onnx as po
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    labp = _labels(ctx, "dataset_pca", F.PCA)
    if not np.array_equal(lab.records["pose"], labp.records["pose"]):
        raise Incomplete("the PCA dataset holds different camera poses than the free-oriented "
                         "dataset (different views/shells/seed); regenerate with the same parameters")
    if not np.array_equal(lab.records["sahCost"], labp.records["sahCost"]):
        raise Incomplete("the PCA dataset's SAH costs differ from the free-oriented dataset's")
    views = [v for v in test if labp.valid[v]]
    sha = po.sha256_file(Path(ctx.out["dataset_pca"]))
    csv_path = ctx.stage_dir / "pca_best_offset.csv"
    po.write_predictions_csv(csv_path, "root",
                             [[v, F.PCA.id, int(labp.normal[v]), float(labp.t[v]), 0.0, 0.0] for v in views],
                             onnx=Path("none"), model_sha256="pca-best-offset-per-view",
                             train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / "pca"
    proc = fc.run([exe, "--labels", ctx.out["dataset_pca"], "--predictions", csv_path, "--out", prefix,
                   "--required-eta", str(REQUIRED_ETA), "--split-name", "PCA family best offset"],
                  log=ctx.stage_dir / "pca.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score the PCA planes: {tail}")
    return _views_csv(str(prefix) + "_views.csv")


def _latency_us(onnx_path: Path, sample: np.ndarray, iters: int = 2000, warmup: int = 200) -> Dict[str, float]:
    """Batch-1 onnxruntime session.run latency (CPU, 1 thread). Includes the Python binding
    overhead, so it is an upper bound on the C++ bridge's figure."""
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = 1
    sess = ort.InferenceSession(str(onnx_path), so, providers=["CPUExecutionProvider"])
    x = {INPUT_NAME: np.asarray(sample, dtype=np.float32).reshape(1, -1)}
    for _ in range(warmup):
        sess.run(None, x)
    ts = np.empty(iters)
    for i in range(iters):
        t0 = time.perf_counter_ns()
        sess.run(None, x)
        ts[i] = (time.perf_counter_ns() - t0) / 1e3
    return {"mean_us": float(ts.mean()), "p50_us": float(np.percentile(ts, 50)),
            "p99_us": float(np.percentile(ts, 99)), "iters": iters}


def stage_eval_baselines(ctx: Context) -> Dict[str, Any]:
    """The five baselines of spec section 6, every cost from nosp_pred_eval."""
    lab = _labels(ctx)
    test = [int(v) for v in _split_indices(ctx)["test"]]
    res = ctx.out["eval_results"][0]
    model = _views_csv(res["views_csv"])
    pca = _score_pca(ctx, lab, test)

    common = [v for v in test if v in model and v in pca
              and model[v]["degenerate"] == 0 and pca[v]["degenerate"] == 0]
    if not common:
        raise Incomplete("no held-out view has a non-degenerate model plane and PCA plane")
    cost = {name: np.array([row[v][col] for v in common], dtype=np.float64)
            for name, (row, col) in {"nosp": (model, "pred_cost"), "aa_sah": (model, "sah_cost_dataset"),
                                     "exhaustive": (model, "opt_cost"), "pca": (pca, "pred_cost")}.items()}
    mean = {k: float(v.mean()) for k, v in cost.items()}
    nosp_aa = float(cost["nosp"].sum() / cost["aa_sah"].sum())
    nosp_pca = float(cost["nosp"].sum() / cost["pca"].sum())
    beats_aa = float(100.0 * np.mean(cost["nosp"] < cost["aa_sah"]))
    beats_pca = float(100.0 * np.mean(cost["nosp"] < cost["pca"]))

    export = ctx.out["onnx_exports"][ctx.p["split"]][0]
    sample = _features(ctx, lab.records[np.asarray(common[:1], dtype=np.int64)])[0]
    lat = _latency_us(Path(export["onnx"]), sample)

    ctx.metrics.update(
        views_scored=len(common), views_test=len(test),
        mean_cost_aa_sah=round(mean["aa_sah"], 3), mean_cost_pca=round(mean["pca"], 3),
        mean_cost_exhaustive=round(mean["exhaustive"], 3), mean_cost_nosp=round(mean["nosp"], 3),
        nosp_vs_aa_ratio=round(nosp_aa, 4), nosp_vs_pca_ratio=round(nosp_pca, 4),
        exhaustive_vs_aa_ratio=round(float(cost["exhaustive"].sum() / cost["aa_sah"].sum()), 4),
        beats_aa_percent=round(beats_aa, 1), beats_pca_percent=round(beats_pca, 1),
        inference_latency_us=round(lat["mean_us"], 2), inference_latency_p99_us=round(lat["p99_us"], 2))

    sah = mean["aa_sah"]
    lines = [
        "# Five-Baseline Benchmark: View-Conditioned Parameter Predictor (bunny, measured)", "",
        f"{len(common)} of {len(test)} held-out views scored ({ctx.p['split']} split, seed {ctx.out['seed']}); "
        f"every cost is nosp_pred_eval's rebuild + ray trace (family 3 / PCA family).",
        f"Dataset: `{ctx.out['dataset']}`  ", f"PCA dataset: `{ctx.out['dataset_pca']}`  ", "",
        "| Baseline | Mean traversal cost | cost / AA-SAH | cost / PCA | NOSP beats it |",
        "|---|---:|---:|---:|---:|",
        f"| 1. AA-SAH (tool SAH baseline) | {mean['aa_sah']:.3f} | 1.0000 | {mean['aa_sah'] / mean['pca']:.4f} | {beats_aa:.1f}% |",
        "| 2. Median split | not_implemented | - | - | - |",
        f"| 3. PCA family (best offset per view) | {mean['pca']:.3f} | {mean['pca'] / sah:.4f} | 1.0000 | {beats_pca:.1f}% |",
        f"| 4. Exhaustive family-3 search (label bestCost) | {mean['exhaustive']:.3f} | {mean['exhaustive'] / sah:.4f} | {mean['exhaustive'] / mean['pca']:.4f} | - |",
        f"| 5. **NOSP neural proposal (snapped normal)** | **{mean['nosp']:.3f}** | **{nosp_aa:.4f}** | **{nosp_pca:.4f}** | - |",
        "",
        f"- Median row: {MEDIAN_REASON}",
        f"- Inference latency (onnxruntime CPU, batch 1, 1 thread, includes Python overhead): "
        f"mean **{lat['mean_us']:.2f} us**, p50 {lat['p50_us']:.2f}, p99 {lat['p99_us']:.2f} (target < 100 us).",
        f"- nosp_pred_eval summary on all {res['views']} held-out views: costRatio {res['costRatio']:.5f}, "
        f"oracleCostRatio {res['oracleCostRatio']:.5f}, meanEta {res['meanEta']:.4f}, "
        f"degenerate {res['degenerateCount']}.",
        "- The normal is snapped to the nearest of the 21 family-3 icosphere normals; true continuous "
        "normals would need a new nosp_pred_eval mode. t is continuous.",
    ]
    rep = ctx.stage_dir / "five_baseline_report.md"
    rep.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines) + "\n")
    return {"report": rep.relative_to(ctx.root).as_posix(), "latency": lat,
            "median": "not_implemented", "median_reason": MEDIAN_REASON}


def stage_verdict(ctx: Context) -> Dict[str, Any]:
    """Evaluates the gate criteria for PASS / FAIL."""
    keys = ("nosp_vs_aa_ratio", "nosp_vs_pca_ratio", "inference_latency_us")
    row = {"unit": "run", **{k: ctx.metrics.get(k) for k in keys}}
    if row["nosp_vs_pca_ratio"] is None:  # not measured is INCOMPLETE, never a FAIL
        raise Incomplete("the PCA baseline was not measured; no gate decision")
    result = GATE_SPEC.evaluate([row])
    return ctx.decide_gate(
        result, report=ctx.out.get("report"),
        note=(f"nosp_vs_aa={row['nosp_vs_aa_ratio']}, nosp_vs_pca={row['nosp_vs_pca_ratio']}, "
              f"latency_us={row['inference_latency_us']}; 'view-smoothness regularized' is a "
              f"training property (nearest-view smoothness term), not a measured criterion; "
              f"median baseline not implemented"))


# ---------------------------------------------------------------------------
# Pipeline Assembly
# ---------------------------------------------------------------------------

PIPE = Pipeline(
    IDEA,
    gate=GATE_DESCRIPTION,
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, split="interleaved"),
        full=dict(views=1000, rays=64, seeds=[1337], epochs=100),
        quick=dict(views=40, rays=16, seeds=[1337], epochs=3),
    ),
    stages=[
        S.datagen(families=FAM.name),
        stage_pca_dataset(),
        Stage("geometry_features", stage_geometry_features, "bunny covariance / extents / PCA axis"),
        Stage("train_proposal", stage_train_proposal, "MLP on the measured family-3 (normal, t) labels"),
        Stage("export_onnx", stage_export_onnx, "ONNX + provenance under _output (not assets/neural)"),
        stage_predict(),
        stage_eval(),
        Stage("eval_baselines", stage_eval_baselines, "AA-SAH / PCA / exhaustive / NOSP + latency"),
        Stage("verdict", stage_verdict, "GateSpec decision"),
    ],
)


if __name__ == "__main__":
    PIPE.main()
