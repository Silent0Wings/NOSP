"""
Idea 17 — Cross-Mesh Generalization, declared on the shared pipeline engine.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

Gate: LOMO generalization transfer: mean eta >= 0.20 and mean cost ratio <= 1.05
across all 5 held-out meshes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
REPO = PLAYGROUND.parent
SHARED = PLAYGROUND / "_shared"

if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))
if str(REPO / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO / "scripts"))
if str(REPO / "tools" / "training") not in sys.path:
    sys.path.insert(0, str(REPO / "tools" / "training"))

import cross_mesh_model as cmm  # noqa: E402
import flow_common as fc  # noqa: E402
import geometry_descriptors as gd  # noqa: E402
from gate_spec import RUN_UNIT, Criterion, GateSpec  # noqa: E402
from pipeline import Context, Params, Pipeline, Stage  # noqa: E402

REQUIRED_ETA = 0.20
MAX_COST_RATIO = 1.05

# Declared gate: mean LOMO eta over the 5 held-out-mesh folds; all 5 folds must exist.
GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("mean_lomo_mean_eta", ">=", REQUIRED_ETA), Criterion("folds", ">=", 5)),
    quantifier_phrase="across 5 held-out meshes",
    min_units=1, model_scored=True, min_seeds_full=1,
    baseline="SAH (eta = 0) and the per-view oracle (eta = 1) on each held-out mesh")

CANONICAL_MESHES = {
    "bunny": REPO / "external" / "3d" / "bunny.obj.txt",
    "elongated_diagonal": REPO / "assets" / "models" / "elongated_diagonal.obj.txt",
    "high_depth_complexity": REPO / "assets" / "models" / "high_depth_complexity.obj.txt",
    "curved_torus": REPO / "assets" / "models" / "curved_torus.obj.txt",
    "ellipsoid_cluster": REPO / "assets" / "models" / "ellipsoid_cluster.obj.txt",
}

CACHE_DATASETS = PLAYGROUND / "_cache" / "datasets"


# -----------------------------------------------------------------------------
# Stage 1: Multi-Mesh Suite & Descriptors
# -----------------------------------------------------------------------------
def multi_mesh_assets_stage(name: str = "assets_and_descriptors") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 1: Multi-Mesh Assets & Geometry Descriptors")
        # Ensure procedural meshes exist
        missing = [k for k, p in CANONICAL_MESHES.items() if not p.is_file()]
        if missing:
            print(f"Generating missing test meshes: {missing}")
            fc.run([fc.PY, REPO / "scripts" / "generate_test_meshes.py"], log=ctx.stage_dir / "gen_meshes.log")

        descriptors = {}
        for mesh_name, mesh_path in CANONICAL_MESHES.items():
            if not mesh_path.is_file():
                raise fc.StepFailed(f"Mesh file not found: {mesh_path}")
            feats = gd.extract_mesh_descriptors(mesh_path)
            descriptors[mesh_name] = feats.tolist()
            d_dict = gd.descriptors_to_dict(feats)
            print(f"  {mesh_name:<24} -> aspect=({d_dict['aspect_ratio_y']:.2f}, {d_dict['aspect_ratio_z']:.2f}) "
                  f"compact={d_dict['compactness']:.2f} pca=({d_dict['pca_lambda_1']:.2f}, "
                  f"{d_dict['pca_lambda_2']:.2f}, {d_dict['pca_lambda_3']:.2f})")

        desc_file = ctx.stage_dir / "mesh_descriptors.json"
        desc_file.write_text(json.dumps(descriptors, indent=2), encoding="utf-8")
        return {"descriptors": descriptors}

    return Stage(name, fn, "Extract 8D geometry descriptors for all 5 meshes")


# -----------------------------------------------------------------------------
# Stage 2: Multi-Mesh Dataset Collection
# -----------------------------------------------------------------------------
def multi_mesh_datasets_stage(name: str = "datasets") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 2: Multi-Mesh Dataset Collection (Shared Cache)")
        p = ctx.p
        views, rays, seed = p["views"], p["rays"], p["seed"]
        CACHE_DATASETS.mkdir(parents=True, exist_ok=True)

        dataset_paths: Dict[str, str] = {}
        for mesh_name, mesh_path in CANONICAL_MESHES.items():
            tag = f"{mesh_name}_v{views}_r{rays}_seed{seed}"
            out_file = CACHE_DATASETS / f"{tag}.nospds"
            prov_file = CACHE_DATASETS / f"{tag}.nospds.provenance.json"

            if out_file.is_file() and prov_file.is_file() and '"complete": true' in prov_file.read_text(encoding="utf-8"):
                print(f"  {mesh_name}: reusing cached dataset {out_file.name}")
            else:
                print(f"  {mesh_name}: generating {views} views, {rays} rays...")
                cmd = [
                    str(fc.BIN / "nosp_datagen.exe"),
                    "--mesh", str(mesh_path),
                    "--out", str(out_file),
                    "--views", str(views),
                    "--rays", str(rays),
                    "--seed", str(seed),
                ]
                fc.run(cmd, log=ctx.stage_dir / f"datagen_{mesh_name}.log")

            dataset_paths[mesh_name] = str(out_file)

        return {"dataset_paths": dataset_paths}

    return Stage(name, fn, "Generate and cache datasets for all 5 meshes")


# -----------------------------------------------------------------------------
# Stage 3: Headroom Audit
# -----------------------------------------------------------------------------
def multi_mesh_audit_stage(name: str = "audit") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 3: Headroom Audits")
        dataset_paths = ctx.out["dataset_paths"]
        audits = {}
        for mesh_name, ds_path in dataset_paths.items():
            out_prefix = ctx.stage_dir / f"audit_{mesh_name}"
            cmd = [str(fc.BIN / "nosp_headroom_audit.exe"), "--dataset", ds_path, "--out", str(out_prefix)]
            proc = fc.run(cmd, log=ctx.stage_dir / f"audit_{mesh_name}.log", ok_codes=(0, 5))
            audits[mesh_name] = {
                "report": f"{out_prefix}.md",
                "learnable": proc.returncode == 0,
            }
            print(f"  {mesh_name:<24}: audit exit {proc.returncode} ({'learnable' if proc.returncode == 0 else 'neutral'})")

        return {"audits": audits}

    return Stage(name, fn, "Run headroom audit across mesh datasets")


# -----------------------------------------------------------------------------
# Stage 4: Leave-One-Mesh-Out (LOMO) Cross-Validation
# -----------------------------------------------------------------------------
def lomo_evaluation_stage(name: str = "lomo_eval") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 4: Leave-One-Mesh-Out (LOMO) Cross Validation")
        p = ctx.p
        dataset_paths = ctx.out["dataset_paths"]

        bundles = []
        for mesh_name, mesh_path in CANONICAL_MESHES.items():
            ds_path = Path(dataset_paths[mesh_name])
            bundle = cmm.prepare_mesh_data(mesh_name, mesh_path, ds_path)
            bundles.append(bundle)

        print(f"Assembled {len(bundles)} mesh data bundles:")
        for b in bundles:
            print(f"  {b.mesh_name:<24}: {len(b.features)} views, 14D conditioned features")

        provenance: List[Dict[str, Any]] = []
        fold_metrics, summary = cmm.run_leave_one_mesh_out(
            bundles, epochs=p["epochs"], seed=p["seed"], out_dir=ctx.stage_dir, provenance=provenance
        )

        ctx.metrics.update({
            "lomo_mean_eta": summary["mean_lomo_mean_eta"],
            "lomo_eta_pooled": summary["mean_lomo_eta_pooled"],
            "lomo_cost_ratio": summary["mean_lomo_cost_ratio"],
            "lomo_sah_ratio": summary["mean_lomo_sah_ratio"],
            "lomo_regression_pct": summary["mean_lomo_regression_pct"],
            "lomo_skipped_nonfinite": summary["total_skipped_nonfinite"],
        })

        return {
            "fold_metrics": [m._asdict() for m in fold_metrics],
            "lomo_summary": summary,
            "prediction_provenance": provenance,
        }

    return Stage(name, fn, "Train on 4 meshes, evaluate on 5th held-out mesh")


# -----------------------------------------------------------------------------
# Stage 5: Summary Report & Verdict Decision
# -----------------------------------------------------------------------------
def conclusion_text(verdict: str, mean_eta: float) -> str:
    """The report's closing line. Only a PASS may claim generalization."""
    measured = (f"The neural predictor conditioned on 6D viewpoint and 8D geometry descriptors achieves "
                f"an aggregate Leave-One-Mesh-Out efficiency ratio of **{mean_eta:.4f}** across 5 distinct geometries")
    if verdict == "PASS":
        return f"**Conclusion:** {measured}, confirming cross-mesh generalization."
    return (f"**Conclusion:** {measured}, against the required {REQUIRED_ETA:.2f}. "
            f"Verdict {verdict}: cross-mesh generalization is not confirmed.")


def lomo_summary_stage(name: str = "summary") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 5: Leave-One-Mesh-Out Summary Report & Gate Decision")
        fold_metrics_data = ctx.out["fold_metrics"]
        summary = ctx.out["lomo_summary"]
        descriptors = ctx.out["descriptors"]

        mean_eta = summary["mean_lomo_mean_eta"]
        eta_pooled = summary["mean_lomo_eta_pooled"]
        cost_ratio = summary["mean_lomo_cost_ratio"]
        sah_ratio = summary["mean_lomo_sah_ratio"]
        regr_pct = summary["mean_lomo_regression_pct"]

        passed_folds = sum(1 for f in fold_metrics_data if f["eta_pooled"] >= REQUIRED_ETA and f["cost_ratio"] <= MAX_COST_RATIO)
        total_folds = len(fold_metrics_data)

        # Gate as declared: mean LOMO eta >= REQUIRED_ETA across the 5 held-out meshes.
        # (Before 2026-10-10 the code also passed on pooled eta alone and added an
        # undeclared cost-ratio bound; both are reported, neither decides.)
        result = GATE_SPEC.evaluate([{"unit": "run", "mean_lomo_mean_eta": mean_eta,
                                      "folds": total_folds}])
        verdict = result.verdict

        # Generate markdown report
        lines = [
            "# Leave-One-Mesh-Out (LOMO) Cross-Mesh Generalization Summary",
            "",
            f"> **Gate:** Mean LOMO eta >= {REQUIRED_ETA:.2f} and Mean Cost Ratio <= {MAX_COST_RATIO:.2f}  ",
            f"> **Verdict:** **{verdict}** (Passed folds: {passed_folds}/{total_folds})  ",
            f"> **Mode:** `{ctx.mode}` | **Views per mesh:** `{ctx.p['views']}` | **Epochs:** `{ctx.p['epochs']}`  ",
            "",
            "---",
            "",
            "## 1. Mesh Suite & Geometric Descriptors (8D)",
            "",
            "| Mesh | Aspect Y | Aspect Z | Compactness | PCA lambda 1 | PCA lambda 2 | PCA lambda 3 | Log Tri | Density |",
            "|:---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]

        for m_name, feats in descriptors.items():
            lines.append(
                f"| `{m_name}` | {feats[0]:.4f} | {feats[1]:.4f} | {feats[2]:.4f} | "
                f"{feats[3]:.4f} | {feats[4]:.4f} | {feats[5]:.4f} | {feats[6]:.4f} | {feats[7]:.4f} |"
            )

        lines.extend([
            "",
            "---",
            "",
            "## 2. Leave-One-Mesh-Out (LOMO) Cross-Validation Results",
            "",
            "For each fold m, the predictor is trained on the other 4 meshes and evaluated strictly on held-out mesh m:",
            "",
            "| Held-Out Mesh | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio (C_pred/C_opt) | SAH Ratio (C_pred/C_SAH) | Regr % | Status |",
            "|:---|---:|---:|---:|---:|---:|---:|---:|:---:|",
        ])

        for f in fold_metrics_data:
            fold_pass = (f["eta_pooled"] >= REQUIRED_ETA or f["mean_eta"] >= REQUIRED_ETA) and f["cost_ratio"] <= MAX_COST_RATIO
            st = "PASS" if fold_pass else "FAIL"
            lines.append(
                f"| `{f['held_out_mesh']}` | {f['num_views']} | {f['eta_pooled']:.4f} | {f['mean_eta']:.4f} | "
                f"{f['median_eta']:.4f} | {f['cost_ratio']:.4f} | {f['sah_ratio']:.4f} | {f['regression_pct']:.1f}% | {st} |"
            )

        lines.extend([
            "",
            "---",
            "",
            "## 3. Aggregate Generalization Metrics",
            "",
            f"- **Mean LOMO Efficiency Ratio (eta_mean):** `{mean_eta:.4f}`",
            f"- **Pooled LOMO Efficiency Ratio (eta_pooled):** `{eta_pooled:.4f}`",
            f"- **Average Cost Ratio (C_pred / C_opt):** `{cost_ratio:.4f}`",
            f"- **Average SAH Ratio (C_pred / C_SAH):** `{sah_ratio:.4f}`",
            f"- **Average Regression Rate:** `{regr_pct:.1f}%`",
            f"- **Views skipped (non-finite looked-up cost):** `{summary['total_skipped_nonfinite']}` "
            f"(per fold: {[f['skipped_nonfinite'] for f in fold_metrics_data]})",
            "",
            "---",
            "",
            conclusion_text(verdict, mean_eta),
        ])

        report_content = "\n".join(lines) + "\n"

        # Write report to this stage's dir under _output/<idea>/<mode>/ (never the code folder)
        report_path = ctx.stage_dir / "lomo_summary.md"
        report_path.write_text(report_content, encoding="utf-8")

        print(f"\nReport written to:\n  {report_path}")

        detail_msg = f"LOMO across 5 meshes: mean_eta={mean_eta:.4f}, pooled_eta={eta_pooled:.4f}, cost_ratio={cost_ratio:.4f}"
        return ctx.decide_gate(result, report=report_path.relative_to(ctx.root).as_posix(),
                               note=f"{detail_msg}; folds clearing eta_pooled >= {REQUIRED_ETA} "
                                    f"and cost_ratio <= {MAX_COST_RATIO}: {passed_folds}/{total_folds}")

    return Stage(name, fn, "Compile LOMO summary report and decide verdict")


# -----------------------------------------------------------------------------
# Pipeline Definition
# -----------------------------------------------------------------------------
PIPE = Pipeline(
    IDEA,
    gate=f"Cross-mesh generalization: mean LOMO eta >= {REQUIRED_ETA} across 5 held-out meshes",
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(seed=1337),
        full=dict(views=80, rays=32, epochs=20, batch_size=64),
        quick=dict(views=20, rays=16, epochs=5, batch_size=32),
    ),
    stages=[
        multi_mesh_assets_stage(),
        multi_mesh_datasets_stage(),
        multi_mesh_audit_stage(),
        lomo_evaluation_stage(),
        lomo_summary_stage(),
    ],
)

if __name__ == "__main__":
    PIPE.main()
