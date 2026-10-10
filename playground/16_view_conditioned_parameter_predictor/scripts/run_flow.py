"""Idea 16 — View-Conditioned Parameter Predictor Flow.
Declared on the shared pipeline engine (pipeline.Pipeline).

Gate:
NOSP-oriented beats AA-SAH and PCA on diagonal-band scene (mean cost ratio <= 1.00),
inference latency < 0.1 ms, and view-smoothness maintained.
"""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
_training = IDEA.parents[1] / "tools" / "training"
for p in (str(_shared), str(_training)):
    if p not in sys.path:
        sys.path.insert(0, p)

import flow_common as fc  # noqa: E402
from gate_spec import RUN_UNIT, Criterion, GateSpec  # noqa: E402
import stages as S  # noqa: E402
from pipeline import Context, GateFailed, Params, Pipeline, Stage  # noqa: E402
import view_parameter_predictor as vpp  # noqa: E402

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


GATE_DESCRIPTION = (
    "NOSP-oriented beats AA-SAH and PCA (cost ratio <= 1.00), "
    "inference latency < 0.1 ms, and view-smoothness regularized."
)

GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("nosp_vs_aa_ratio", "<=", 1.0),
              Criterion("nosp_vs_pca_ratio", "<=", 1.0),
              Criterion("inference_latency_us", "<", 100.0)),
    quantifier_phrase="NOSP-oriented beats AA-SAH and PCA",
    min_units=1, model_scored=True, min_seeds_full=1,
    baseline="AA-SAH and PCA-oriented splits on the same views")


# ---------------------------------------------------------------------------
# Pipeline Stages
# ---------------------------------------------------------------------------

def stage_dataset(ctx: Context) -> Dict[str, Any]:
    """Generates synthetic 3D diagonal-band point cluster for oriented partitioning."""
    p = ctx.p
    seed = p.get("datagen_seed", 1337)
    points = vpp.generate_diagonal_band_points(n_points=400, seed=seed)

    pts_file = ctx.stage_dir / "points.npy"
    np.save(pts_file, points)

    return {
        "points_file": str(pts_file),
        "point_count": len(points),
    }


def stage_geometry_features(ctx: Context) -> Dict[str, Any]:
    """Extracts covariance, bounding box extents, and dominant PCA axis."""
    pts_file = Path(ctx.out["points_file"])
    points = np.load(pts_file)

    desc = vpp.compute_geometry_descriptors(points)
    desc_file = ctx.stage_dir / "geometry_descriptors.json"
    desc_file.write_text(json.dumps(desc.to_dict(), indent=2), encoding="utf-8")

    ctx.metrics["pca_lambda_max"] = round(desc.lambda_max, 4)
    ctx.metrics["pca_lambda_2"] = round(desc.lambda_2, 4)

    return {
        "geometry_file": str(desc_file),
        "pca_axis": desc.pca_axis.tolist(),
        "lambda_max": desc.lambda_max,
        "lambda_2": desc.lambda_2,
    }


def stage_train_proposal(ctx: Context) -> Dict[str, Any]:
    """Trains ViewConditionedParameterMLP with supervised imitation and smoothness loss."""
    if not TORCH_AVAILABLE:
        raise RuntimeError("PyTorch is required for proposal training.")

    p = ctx.p
    pts_file = Path(ctx.out["points_file"])
    points = np.load(pts_file)

    views = p.get("views", 80)
    epochs = p.get("epochs", 25)
    radius = p.get("radius", 8.0)
    seed = p.get("datagen_seed", 1337)

    orbit_ds = vpp.create_dataset_from_orbit(points, num_views=views, radius=radius, seed=seed)
    model, summary = vpp.train_proposal_model(orbit_ds, epochs=epochs, batch_size=16)

    ckpt_file = ctx.stage_dir / "proposal_model.pt"
    torch.save(model.state_dict(), ckpt_file)

    ctx.metrics["final_train_loss"] = round(summary["final_train_loss"], 4)
    ctx.metrics["final_val_loss"] = round(summary["final_val_loss"], 4)
    ctx.metrics["val_loss_normal"] = round(summary["final_val_normal_loss"], 4)
    ctx.metrics["val_loss_offset"] = round(summary["final_val_offset_loss"], 4)

    return {
        "checkpoint": str(ckpt_file),
        "final_train_loss": summary["final_train_loss"],
        "final_val_loss": summary["final_val_loss"],
    }


def stage_export_onnx(ctx: Context) -> Dict[str, Any]:
    """Exports trained proposal model to ONNX format."""
    if not TORCH_AVAILABLE:
        raise RuntimeError("PyTorch is required for ONNX export.")

    ckpt_file = Path(ctx.out["checkpoint"])
    model = vpp.ViewConditionedParameterMLP()
    model.load_state_dict(torch.load(ckpt_file, map_location="cpu"))
    model.eval()

    # Export to stage dir and shared asset dir
    stage_onnx = ctx.stage_dir / "nosp_view_param_predictor.onnx"
    vpp.export_to_onnx(model, stage_onnx)

    asset_onnx = fc.REPO / "assets" / "neural" / "nosp_view_param_predictor.onnx"
    asset_onnx.parent.mkdir(parents=True, exist_ok=True)
    vpp.export_to_onnx(model, asset_onnx)

    onnx_bytes = stage_onnx.stat().st_size
    ctx.metrics["onnx_size_bytes"] = onnx_bytes

    return {
        "onnx_path": str(stage_onnx),
        "onnx_size_bytes": onnx_bytes,
    }


def stage_eval_baselines(ctx: Context) -> Dict[str, Any]:
    """Evaluates the 5 baselines from spec §6 and checks latency budget."""
    p = ctx.p
    pts_file = Path(ctx.out["points_file"])
    points = np.load(pts_file)
    test_views = p.get("test_views", 30)
    radius = p.get("radius", 8.0)

    model = None
    if TORCH_AVAILABLE and "checkpoint" in ctx.out:
        ckpt_file = Path(ctx.out["checkpoint"])
        if ckpt_file.is_file():
            model = vpp.ViewConditionedParameterMLP()
            model.load_state_dict(torch.load(ckpt_file, map_location="cpu"))
            model.eval()

    # Measure inference latency
    geom = vpp.compute_geometry_descriptors(points)
    cam_pos = np.array([0.0, 5.0, radius], dtype=np.float32)
    tgt = np.array([0.0, 0.0, 0.0], dtype=np.float32)
    up = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    feat = vpp.encode_features(cam_pos, tgt, up, 45.0, geom)

    latency_us = 0.0
    if model is not None:
        batch_input = torch.tensor(np.repeat(feat.reshape(1, -1), 100, axis=0), dtype=torch.float32)
        # Warmup
        for _ in range(5):
            _ = model(batch_input)
        t0 = time.perf_counter()
        n_iters = 50
        for _ in range(n_iters):
            _ = model(batch_input)
        t1 = time.perf_counter()
        latency_us = ((t1 - t0) * 1e6) / float(n_iters * 100)

    bench = vpp.run_five_baseline_benchmark(
        points, model=model, num_test_views=test_views, radius=radius
    )

    ctx.metrics["mean_cost_aa_sah"] = round(bench["mean_cost_aa_sah"], 3)
    ctx.metrics["mean_cost_median"] = round(bench["mean_cost_median"], 3)
    ctx.metrics["mean_cost_pca"] = round(bench["mean_cost_pca"], 3)
    ctx.metrics["mean_cost_oracle"] = round(bench["mean_cost_oracle"], 3)
    ctx.metrics["mean_cost_nosp"] = round(bench["mean_cost_nosp"], 3)
    ctx.metrics["nosp_vs_aa_ratio"] = round(bench["nosp_vs_aa_ratio"], 4)
    ctx.metrics["nosp_vs_pca_ratio"] = round(bench["nosp_vs_pca_ratio"], 4)
    ctx.metrics["beats_aa_percent"] = round(bench["beats_aa_percent"], 1)
    ctx.metrics["beats_pca_percent"] = round(bench["beats_pca_percent"], 1)
    ctx.metrics["inference_latency_us"] = round(latency_us, 2)

    # Generate Markdown Report
    lines = [
        "# Five-Baseline Benchmark Report: View-Conditioned Parameter Predictor",
        "",
        f"Evaluated across {bench['num_test_views']} held-out camera viewpoints on diagonal-band geometry.",
        "",
        "| Baseline | Traversal Cost (Mean) | vs AA-SAH | vs PCA | Beats Rate |",
        "|---|---:|---:|---:|---:|",
        f"| **1. AA-SAH** | {bench['mean_cost_aa_sah']:.3f} | 1.000 | {bench['mean_cost_aa_sah'] / bench['mean_cost_pca']:.3f} | - |",
        f"| **2. Median Split** | {bench['mean_cost_median']:.3f} | {bench['mean_cost_median'] / bench['mean_cost_aa_sah']:.3f} | {bench['mean_cost_median'] / bench['mean_cost_pca']:.3f} | - |",
        f"| **3. PCA-Oriented** | {bench['mean_cost_pca']:.3f} | {bench['mean_cost_pca'] / bench['mean_cost_aa_sah']:.3f} | 1.000 | - |",
        f"| **4. Exhaustive Search (Oracle)** | {bench['mean_cost_oracle']:.3f} | {bench['mean_cost_oracle'] / bench['mean_cost_aa_sah']:.3f} | {bench['mean_cost_oracle'] / bench['mean_cost_pca']:.3f} | 100.0% |",
        f"| **5. NOSP Neural Proposal** | **{bench['mean_cost_nosp']:.3f}** | **{bench['nosp_vs_aa_ratio']:.4f}** | **{bench['nosp_vs_pca_ratio']:.4f}** | **{bench['beats_pca_percent']:.1f}%** |",
        "",
        f"- Inference latency: **{latency_us:.2f} µs** (< 100 µs target).",
        f"- NOSP vs AA-SAH cost ratio: **{bench['nosp_vs_aa_ratio']:.4f}** (lower is better).",
        f"- NOSP vs PCA cost ratio: **{bench['nosp_vs_pca_ratio']:.4f}**.",
    ]

    rep_file = ctx.stage_dir / "five_baseline_report.md"
    rep_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Also write to playground reports directory
    reports_dir = IDEA / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "five_baseline_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n" + "\n".join(lines) + "\n")
    return bench


def stage_verdict(ctx: Context) -> Dict[str, Any]:
    """Evaluates the gate criteria for PASS / FAIL."""
    # A metric the benchmark did not measure is absent here and FAILS its criterion.
    # (Before 2026-10-10 a missing latency defaulted to 0.0 us -- a pass -- and the
    # declared "beats AA-SAH" condition was not checked at all.)
    row = {"unit": "run", **{k: ctx.metrics.get(k) for k in
                             ("nosp_vs_aa_ratio", "nosp_vs_pca_ratio", "inference_latency_us")}}
    result = GATE_SPEC.evaluate([row])
    return ctx.decide_gate(
        result, report="reports/five_baseline_report.md",
        note=(f"nosp_vs_aa={row['nosp_vs_aa_ratio']}, nosp_vs_pca={row['nosp_vs_pca_ratio']}, "
              f"latency_us={row['inference_latency_us']}; 'view-smoothness regularized' is a "
              f"training property, not a measured criterion"))


# ---------------------------------------------------------------------------
# Pipeline Assembly
# ---------------------------------------------------------------------------

PIPE = Pipeline(
    IDEA,
    gate=GATE_DESCRIPTION,
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(datagen_seed=1337, radius=8.0),
        full=dict(views=80, epochs=25, test_views=30),
        quick=dict(views=20, epochs=3, test_views=10),
    ),
    stages=[
        # VOID 2026-10-10 (audit_20261010-154335): the old dataset was a generated
        # 400-point cloud and every cost a hand formula (occlusion_benefit = 1 - 0.25 cos);
        # no tree was built and no ray traced. Rebuild on the bunny with measured costs.
        S.not_implemented("dataset", "bunny dataset with free-oriented candidate costs "
                                     "MEASURED in C++ (free-oriented-split-family, family 3); "
                                     "generated point clouds are forbidden (rule 9)"),
        Stage("geometry_features", stage_geometry_features),
        Stage("train_proposal", stage_train_proposal),
        Stage("export_onnx", stage_export_onnx),
        S.not_implemented("eval_baselines", "score AA-SAH / PCA / the model's own predicted "
                                            "oriented planes by rebuild + rays "
                                            "(nosp_pred_eval root mode, family 3)"),
        Stage("verdict", stage_verdict),
    ],
)


if __name__ == "__main__":
    PIPE.main()
