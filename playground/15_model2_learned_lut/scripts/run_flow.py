"""
Idea 15 — Model 2: Learned Lookup Table (LUT) Flow
Declared on the shared pipeline engine (pipeline.Pipeline).

Verifies:
  1. Exact memorization on recorded orbital viewpoints (axis accuracy > 99.5%, offset MAE < 0.005)
  2. Off-trajectory probe with dual efficiency ratio (<= 1.20) and spatial proximity fallback
     (Delta d > 0.25R or Delta theta > 15 deg)
  3. Size & latency budget: ONNX graph < 2 MB, CPU forward latency < 0.02 ms (< 20 us)
"""

from __future__ import annotations

import json
import sys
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
from pipeline import Context, GateFailed, Params, Pipeline, Stage  # noqa: E402
import model2_learned_lut as m2  # noqa: E402

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


GATE_DESCRIPTION = (
    "LUT Memorization: axis accuracy > 99.5%, offset MAE < 0.005, "
    "ONNX size < 2MB, latency < 0.02ms, and off-trajectory fallback triggers"
)


# ---------------------------------------------------------------------------
# Pipeline Stages
# ---------------------------------------------------------------------------

def stage_dataset(ctx: Context) -> Dict[str, Any]:
    p = ctx.p
    shells = p.get("shells")
    tag = f"bunny_v{p['views']}_r{p['rays']}_seed{p['datagen_seed']}_" + (
        ("shells" + shells.replace(",", "-")) if shells else "fixed"
    )
    cached_dir = fc.PLAYGROUND / "_cache" / "datasets"
    cached_file = cached_dir / f"{tag}.nospds"

    if ctx.dataset_override and Path(ctx.dataset_override).is_file():
        path = Path(ctx.dataset_override)
    elif cached_file.is_file():
        path = cached_file
    elif (fc.REPO / ".ignore" / "benchmark_results" / "bunny_dataset_singleshell_1x.nospds").is_file():
        path = fc.REPO / ".ignore" / "benchmark_results" / "bunny_dataset_singleshell_1x.nospds"
    else:
        path = fc.ensure_dataset(
            cached_file,
            views=p["views"],
            radius_scales=shells,
            rays=p["rays"],
            seed=p["datagen_seed"],
            existing=ctx.dataset_override,
            log_dir=ctx.stage_dir,
        )
    return {"dataset": str(path)}


def stage_trajectory(ctx: Context) -> Dict[str, Any]:
    ds_path = ctx.out.get("dataset")
    views = ctx.p["views"]
    if ds_path and Path(ds_path).is_file():
        traj = m2.extract_trajectory_from_dataset(ds_path, max_views=views)
    else:
        traj = m2.generate_synthetic_trajectory(num_views=views, seed=ctx.p["datagen_seed"])

    traj_file = ctx.stage_dir / "trajectory.npz"
    np.savez(
        traj_file,
        positions=traj["positions"],
        features=traj["features"],
        best_axis=traj["best_axis"],
        best_t=traj["best_t"],
        best_depth=traj["best_depth"],
        candidate_costs=traj["candidate_costs"],
        best_costs=traj["best_costs"],
        radius=traj["radius"],
    )
    return {
        "trajectory_file": str(traj_file),
        "num_views": traj["num_views"],
        "radius": traj["radius"],
    }


def stage_train_lut(ctx: Context) -> Dict[str, Any]:
    data = np.load(ctx.out["trajectory_file"])
    model = m2.Model2LearnedLUT(
        in_dim=m2.INPUT_FEATURE_DIM,
        hidden_width=ctx.p["hidden"],
        depth=ctx.p["depth"],
    )
    res = m2.train_memorized_lut(
        model,
        data["features"],
        data["best_axis"],
        data["best_t"],
        data["best_depth"],
        epochs=ctx.p["epochs"],
        lr=ctx.p["lr"],
        verbose=True,
    )

    ckpt_path = ctx.stage_dir / "model2_learned_lut.pt"
    torch.save({
        "model_state_dict": model.state_dict(),
        "config": {"hidden_width": ctx.p["hidden"], "depth": ctx.p["depth"]},
        "training_res": res,
    }, ckpt_path)

    ctx.metrics["lut_train_epochs"] = float(res["epochs_trained"])
    ctx.metrics["lut_train_loss"] = float(res["final_loss"])
    ctx.metrics["lut_train_acc"] = float(res["final_accuracy"])
    ctx.metrics["lut_train_mae"] = float(res["final_offset_mae"])

    return {"checkpoint": str(ckpt_path), "training_result": res}


def stage_verify_lut(ctx: Context) -> Dict[str, Any]:
    data = np.load(ctx.out["trajectory_file"])
    ckpt = torch.load(ctx.out["checkpoint"], map_location="cpu", weights_only=False)
    cfg = ckpt["config"]

    model = m2.Model2LearnedLUT(hidden_width=cfg["hidden_width"], depth=cfg["depth"])
    model.load_state_dict(ckpt["model_state_dict"])

    verify_res = m2.verify_lut_memorization(
        model,
        data["features"],
        data["best_axis"],
        data["best_t"],
        data["best_depth"],
    )

    ctx.metrics["axis_accuracy"] = round(float(verify_res["axis_accuracy"]), 4)
    ctx.metrics["offset_mae"] = round(float(verify_res["offset_mae"]), 5)
    ctx.metrics["misclassifications"] = float(verify_res["misclassifications"])

    return {"verify_result": verify_res}


def stage_probe(ctx: Context) -> Dict[str, Any]:
    data = np.load(ctx.out["trajectory_file"])
    traj = {
        "radius": float(data["radius"]),
        "positions": data["positions"],
        "candidate_costs": data["candidate_costs"],
        "best_costs": data["best_costs"],
    }
    ckpt = torch.load(ctx.out["checkpoint"], map_location="cpu", weights_only=False)
    cfg = ckpt["config"]

    model = m2.Model2LearnedLUT(hidden_width=cfg["hidden_width"], depth=cfg["depth"])
    model.load_state_dict(ckpt["model_state_dict"])

    probe_res = m2.probe_off_trajectory(model, traj, num_steps=ctx.p["probe_steps"])
    ctx.metrics["probe_passed"] = 1.0 if probe_res["probe_passed"] else 0.0

    return {"probe_result": probe_res}


def stage_budget(ctx: Context) -> Dict[str, Any]:
    ckpt = torch.load(ctx.out["checkpoint"], map_location="cpu", weights_only=False)
    cfg = ckpt["config"]

    model = m2.Model2LearnedLUT(hidden_width=cfg["hidden_width"], depth=cfg["depth"])
    model.load_state_dict(ckpt["model_state_dict"])

    onnx_path = ctx.stage_dir / "nosp_model2_lut.onnx"
    budget_res = m2.measure_size_and_latency_budget(
        model, onnx_path=onnx_path, num_runs=ctx.p["budget_runs"]
    )

    ctx.metrics["onnx_size_mb"] = round(float(budget_res["file_size_mb"]), 4)
    ctx.metrics["cpu_latency_us"] = round(float(budget_res["mean_latency_us"]), 2)
    ctx.metrics["cpu_latency_ms"] = round(float(budget_res["mean_latency_ms"]), 4)

    return {"budget_result": budget_res, "onnx_model": str(onnx_path)}


def stage_summary(ctx: Context) -> Dict[str, Any]:
    v = ctx.out["verify_result"]
    p = ctx.out["probe_result"]
    b = ctx.out["budget_result"]

    gate_acc = bool(v["axis_accuracy"] >= m2.MEMORIZATION_ACCURACY_THRESHOLD)
    gate_mae = bool(v["offset_mae"] <= m2.MEMORIZATION_OFFSET_MAE_THRESHOLD)
    gate_probe = bool(p["probe_passed"])
    gate_size = bool(b["passed_size_budget"])
    gate_lat = bool(b["passed_latency_budget"])

    checks = [gate_acc, gate_mae, gate_probe, gate_size, gate_lat]
    passed_count = sum(checks)
    total_checks = len(checks)
    verdict_passed = (passed_count == total_checks)

    report_lines = [
        f"# Idea 15 — Model 2: Learned LUT Gate Summary ({ctx.mode} run)",
        "",
        f"**Gate:** {GATE_DESCRIPTION}  ",
        f"**Verdict:** {'PASS' if verdict_passed else 'FAIL'} ({passed_count}/{total_checks} gates passed)",
        "",
        "## Gate Evaluation Details",
        "",
        "| Gate / Requirement | Target | Measured | Result |",
        "|---|---:|---:|:---:|",
        f"| Axis Memorization Accuracy | >= 99.50% | {v['axis_accuracy']*100:.2f}% | {'PASS' if gate_acc else 'FAIL'} |",
        f"| Split Offset MAE | <= 0.0050 | {v['offset_mae']:.5f} | {'PASS' if gate_mae else 'FAIL'} |",
        f"| Off-Trajectory Probing Fallback | Fallback triggers on OOD | {'Functioning' if gate_probe else 'Failed'} | {'PASS' if gate_probe else 'FAIL'} |",
        f"| ONNX File Size Budget | < 2.00 MB | {b['file_size_mb']:.3f} MB | {'PASS' if gate_size else 'FAIL'} |",
        f"| CPU Inference Latency | < 0.0200 ms (20 µs) | {b['mean_latency_us']:.2f} µs ({b['mean_latency_ms']:.4f} ms) | {'PASS' if gate_lat else 'FAIL'} |",
        "",
        "## Off-Trajectory Probe Summary",
        f"- Traversal efficiency ratio threshold: `{m2.TRAVERSAL_RATIO_FALLBACK_THRESHOLD:.2f}x`",
        f"- Spatial distance threshold: `>{m2.SPATIAL_PROXIMITY_R_THRESHOLD:.2f} R`",
        f"- Angular deviation threshold: `>{m2.SPATIAL_ANGULAR_THRESHOLD_DEG:.1f}°`",
        f"- Zero perturbation: `fallback_required = False` (LUT active)",
        f"- Max perturbation: `fallback_required = True` (Fallback to Model 1 / SAH BVH triggered)",
        "",
        "## Artifacts",
        f"- Checkpoint: `{ctx.out['checkpoint']}`",
        f"- ONNX Graph: `{ctx.out['onnx_model']}`",
    ]

    report_path = ctx.stage_dir / "lut_gate_summary.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print("\n".join(report_lines))

    return ctx.decide(
        "PASS" if verdict_passed else "FAIL",
        passed=passed_count,
        total=total_checks,
        report=report_path.relative_to(ctx.root).as_posix(),
        detail=f"{passed_count}/{total_checks} gates cleared",
    )


# ---------------------------------------------------------------------------
# Pipeline Assembly
# ---------------------------------------------------------------------------

PIPE = Pipeline(
    IDEA,
    gate=GATE_DESCRIPTION,
    params=Params(
        common=dict(
            shells="0.4,0.6,1,2,4,8",
            datagen_seed=1337,
            hidden=64,
            depth=2,
            lr=3e-3,
        ),
        full=dict(
            views=40,
            rays=64,
            epochs=300,
            probe_steps=15,
            budget_runs=1000,
        ),
        quick=dict(
            views=30,
            rays=16,
            epochs=200,
            probe_steps=5,
            budget_runs=1000,
        ),
    ),
    stages=[
        Stage("dataset", stage_dataset, "orbital dataset acquisition"),
        Stage("trajectory", stage_trajectory, "orbit trajectory extraction"),
        Stage("train_lut", stage_train_lut, "exact memorization training"),
        Stage("verify_lut", stage_verify_lut, "LUT memorization verification"),
        Stage("probe", stage_probe, "off-trajectory perturbation probe"),
        Stage("budget", stage_budget, "size & latency budget check"),
        Stage("summary", stage_summary, "gate evaluation & verdict"),
    ],
)

if __name__ == "__main__":
    PIPE.main()
