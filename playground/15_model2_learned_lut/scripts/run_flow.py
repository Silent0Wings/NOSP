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
sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts/probe.py
from gate_spec import RUN_UNIT, Criterion, GateSpec  # noqa: E402
import stages as S  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402
import model2_learned_lut as m2  # noqa: E402

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


GATE_DESCRIPTION = (
    "LUT Memorization: axis accuracy > 99.5%, offset MAE < 0.005 (a convergence check: the trainer stops at "
    "the first epoch reaching it), "
    "ONNX size < 2MB, latency < 0.02ms, and the off-trajectory probe passes (measured: LUT mean "
    "efficiency <= 1.20 and pooled eta > 0 on every in-trust-region shell)"
)

# One run, five conditions, operators exactly as declared above (the code before
# 2026-10-10 used >= / <= for accuracy and MAE; the declared text is binding).
GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("axis_accuracy", ">", 0.995),
              Criterion("offset_mae", "<", 0.005),
              Criterion("file_size_mb", "<", 2.0),
              Criterion("mean_latency_ms", "<", 0.02),
              Criterion("probe_passed", ">=", 1)),
    quantifier_phrase="LUT Memorization:",
    min_units=1, model_scored=True, min_seeds_full=1,
    baseline="memorization thresholds (no competing structure)")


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
    else:
        # Only the dataset these parameters name. (Before 2026-10-10 a missing cache
        # silently fell back to .ignore/benchmark_results/bunny_dataset_singleshell_1x,
        # a different dataset; audit_20261010-154335.)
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
    if not (ds_path and Path(ds_path).is_file()):
        # Rule 9: a missing input is INCOMPLETE, never a synthetic stand-in.
        raise Incomplete(f"no measured dataset at {ds_path!r}; synthetic trajectories are forbidden")
    traj = m2.extract_trajectory_from_dataset(ds_path, max_views=views)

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
        record_indices=traj["record_indices"],
        sah_costs=traj["sah_costs"],
    )
    return {
        "trajectory_file": str(traj_file),
        "num_views": traj["num_views"],
        "radius": traj["radius"],
    }


def stage_train_lut(ctx: Context) -> Dict[str, Any]:
    data = np.load(ctx.out["trajectory_file"])
    # model2-lut-training-nondeterministic: the weights were initialized unseeded, so the
    # offset MAE moved 0.00447-0.00474 between identical runs against a 0.005 gate.
    # Training is full-batch (no shuffling), so seeding the init makes it repeatable.
    torch.manual_seed(int(ctx.p["train_seed"]))
    ctx.metrics["lut_train_seed"] = float(ctx.p["train_seed"])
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


def stage_probe_measured(ctx: Context) -> Dict[str, Any]:
    """Off-trajectory probe on MEASURED costs (probe.py): perturbed poses are collected
    by nosp_datagen --poses and the LUT / best constant are scored there by
    nosp_pred_eval; the efficiency fallback is measured per view."""
    import probe as P  # scripts/probe.py

    if ctx.dataset_override:
        raise Incomplete("the probe regenerates the anchors' cameras from this flow's orbit flags; a --dataset "
                         "override has no such flags")
    p = ctx.p
    data = dict(np.load(ctx.out["trajectory_file"]))
    data["radius"] = float(data["radius"])
    ckpt = torch.load(ctx.out["checkpoint"], map_location="cpu", weights_only=False)
    cfg = ckpt["config"]
    model = m2.Model2LearnedLUT(hidden_width=cfg["hidden_width"], depth=cfg["depth"])
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()
    import feature_encoder as fe

    def encode(px, py, pz, radius, fov):
        return fe.encode_pose_numpy(px, py, pz, target_x=0.0, target_y=0.0, target_z=0.0, bounding_radius=radius,
                                    fov_degrees=fov, include_fourier=True, fourier_bands=4)

    datagen_args = ["--views", str(p["views"]), "--seed", str(p["datagen_seed"])]
    if p.get("shells"):
        datagen_args += ["--radius-scales", p["shells"]]
    res = P.run_probe(stage_dir=ctx.stage_dir, bin_dir=fc.BIN, dataset=Path(ctx.out["dataset"]),
                      datagen_args=datagen_args, rays=int(p["rays"]), trajectory=data, model=model, encode=encode,
                      sha256=lambda path: fc.sha256_file(Path(path)))
    ctx.metrics["probe_passed"] = 1.0 if res["probe_passed"] else 0.0
    for r in res["table"]:
        ctx.metrics[f"probe_{r['shell']}_lut_efficiency"] = round(float(r["lut_efficiency_mean"]), 4)
    # The probe scores the trained checkpoint's own (axis, offset) predictions
    # (lut_root.csv) with nosp_pred_eval: record them with the checkpoint's sha256 so
    # the model-scored gate is traceable to the model that produced them.
    lut_csv = ctx.stage_dir / "lut_root.csv"
    rows = sum(1 for line in lut_csv.read_text(encoding="utf-8").splitlines()
               if line and not line.startswith("#") and not line.startswith("viewId"))
    provenance = [{"csv": str(lut_csv), "onnx": "", "checkpoint": str(ctx.out["checkpoint"]), "mode": "root",
                   "rows": rows, "model_sha256": fc.sha256_file(Path(ctx.out["checkpoint"])),
                   "train_dataset_sha256": fc.sha256_file(Path(ctx.out["dataset"])),
                   "eval_dataset_sha256": fc.sha256_file(Path(res["probe_dataset"]))}]
    return {"probe_result": res, "prediction_provenance": provenance}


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


def _power_state() -> Dict[str, Any]:
    """AC line status (Windows GetSystemPowerStatus) and the CPU load (best effort)."""
    ac = True
    try:
        import ctypes

        class _SPS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

        sps = _SPS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            ac = sps.ACLineStatus == 1
    except (AttributeError, OSError):
        ac = True  # not Windows / no battery API: treat as mains power
    load = None
    try:
        import subprocess
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-CimInstance Win32_Processor).LoadPercentage"],
                             capture_output=True, text=True, timeout=20).stdout.split()
        load = float(out[0]) if out else None
    except (OSError, ValueError, subprocess.SubprocessError):
        load = None
    return {"ac": ac, "cpu_load_pct": load}


def stage_budget(ctx: Context) -> Dict[str, Any]:
    ckpt = torch.load(ctx.out["checkpoint"], map_location="cpu", weights_only=False)
    cfg = ckpt["config"]

    model = m2.Model2LearnedLUT(hidden_width=cfg["hidden_width"], depth=cfg["depth"])
    model.load_state_dict(ckpt["model_state_dict"])

    onnx_path = ctx.stage_dir / "nosp_model2_lut.onnx"
    # idea15-latency-criterion-load-sensitive (owner decision 2026-10-17): the latency
    # criterion is measured perf-style -- best of 5 serial measurements, on AC power
    # only, with the power state and CPU load recorded. On battery the stage refuses
    # (INCOMPLETE) instead of deciding: identical full runs read 14.6-48.7 us.
    power = _power_state()
    ctx.metrics["power_ac"] = 1.0 if power["ac"] else 0.0
    if power["cpu_load_pct"] is not None:
        ctx.metrics["cpu_load_pct_at_budget"] = float(power["cpu_load_pct"])
    if not power["ac"]:
        raise Incomplete("latency is measured on AC power only (perf-style); the machine is on battery")
    runs = []
    budget_res = None
    for _ in range(5):
        r = m2.measure_size_and_latency_budget(model, onnx_path=onnx_path, num_runs=ctx.p["budget_runs"])
        runs.append(float(r["mean_latency_ms"]))
        if budget_res is None or r["mean_latency_ms"] < budget_res["mean_latency_ms"]:
            budget_res = r
    for i, x in enumerate(runs):
        ctx.metrics[f"latency_run{i}_ms"] = round(x, 6)

    ctx.metrics["onnx_size_mb"] = round(float(budget_res["file_size_mb"]), 4)
    ctx.metrics["cpu_latency_us"] = round(float(budget_res["mean_latency_us"]), 2)
    ctx.metrics["cpu_latency_ms"] = round(float(budget_res["mean_latency_ms"]), 4)

    return {"budget_result": budget_res, "onnx_model": str(onnx_path)}


def stage_summary(ctx: Context) -> Dict[str, Any]:
    v = ctx.out["verify_result"]
    p = ctx.out["probe_result"]
    b = ctx.out["budget_result"]

    row = {"unit": "run", "axis_accuracy": v["axis_accuracy"], "offset_mae": v["offset_mae"],
           "probe_passed": bool(p["probe_passed"]), "file_size_mb": b["file_size_mb"],
           "mean_latency_ms": b["mean_latency_ms"]}
    result = GATE_SPEC.evaluate([row])
    # Look criteria up by metric name: GATE_SPEC's order is not the table's order.
    holds = {c.metric: c.holds(row) for c in GATE_SPEC.criteria}
    gate_acc, gate_mae, gate_probe, gate_size, gate_lat = (holds[k] for k in (
        "axis_accuracy", "offset_mae", "probe_passed", "file_size_mb", "mean_latency_ms"))
    passed_count = sum([gate_acc, gate_mae, gate_probe, gate_size, gate_lat])
    total_checks = len(GATE_SPEC.criteria)
    verdict_passed = result.verdict == "PASS"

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
        f"| Split Offset MAE (convergence: training stops at the first epoch <= 0.005) | <= 0.0050 | {v['offset_mae']:.5f} | {'PASS' if gate_mae else 'FAIL'} |",
        f"| Off-Trajectory Probe (measured) | efficiency <= 1.20 and pooled eta > 0 per in-trust-region shell | {'passed' if gate_probe else 'failed'} (see 05_probe/probe.md) | {'PASS' if gate_probe else 'FAIL'} |",
        f"| ONNX File Size Budget | < 2.00 MB | {b['file_size_mb']:.3f} MB | {'PASS' if gate_size else 'FAIL'} |",
        f"| CPU Inference Latency | < 0.0200 ms (20 µs) | {b['mean_latency_us']:.2f} µs ({b['mean_latency_ms']:.4f} ms) | {'PASS' if gate_lat else 'FAIL'} |",
        "",
        "## Off-Trajectory Probe Summary",
        f"- Traversal efficiency ratio threshold: `{m2.TRAVERSAL_RATIO_FALLBACK_THRESHOLD:.2f}x`",
        f"- Spatial distance threshold: `>{m2.SPATIAL_PROXIMITY_R_THRESHOLD:.2f} R`",
        f"- Angular deviation threshold: `>{m2.SPATIAL_ANGULAR_THRESHOLD_DEG:.1f}°`",
        f"- probe_passed: `{bool(p['probe_passed'])}` (per-shell table: `05_probe/probe.md`)",
        "",
        "## Artifacts",
        f"- Checkpoint: `{ctx.out['checkpoint']}`",
        f"- ONNX Graph: `{ctx.out['onnx_model']}`",
    ]

    report_path = ctx.stage_dir / "lut_gate_summary.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print("\n".join(report_lines))

    return ctx.decide_gate(result, report=report_path.relative_to(ctx.root).as_posix(),
                           note=f"{passed_count}/{total_checks} criteria cleared")


# ---------------------------------------------------------------------------
# Pipeline Assembly
# ---------------------------------------------------------------------------

PIPE = Pipeline(
    IDEA,
    gate=GATE_DESCRIPTION,
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(
            shells="0.4,0.6,1,2,4,8",
            datagen_seed=1337,
            train_seed=1337,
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
        # VOID 2026-10-10 (audit_20261010-154335): the old probe priced perturbed poses
        # with the cost tables measured at the UNperturbed poses, and its fallback fired
        # by a distance formula whatever the model did. A real probe needs costs measured
        # at the perturbed poses (C++ rebuild + rays, nosp_pred_eval).
        # Rebuilt 2026-10-16 on MEASURED costs (scripts/probe.py): the perturbed poses are
        # collected (nosp_datagen --poses) and scored by nosp_pred_eval; the 2026-10-10
        # voided probe (cost tables of the unperturbed poses) is no longer called.
        Stage("probe", stage_probe_measured, "off-trajectory probe on measured costs (nosp_pred_eval)"),
        Stage("budget", stage_budget, "size & latency budget check"),
        Stage("summary", stage_summary, "gate evaluation & verdict"),
    ],
)

if __name__ == "__main__":
    # torch's ONNX exporter prints non-ASCII report characters; a legacy Windows
    # console code page would abort the budget stage with UnicodeEncodeError
    # (measured 2026-10-16 quick run). Replace, never crash (export_model2_onnx.py does the same).
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")
    PIPE.main()
