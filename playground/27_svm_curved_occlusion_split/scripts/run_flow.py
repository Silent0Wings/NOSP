"""
Idea 27 — SVM curved occlusion split (plan_svm_curved_occlusion_split.md).

A conditional RFF kernel-SVM field f(x, p) predicts, for the camera position p,
a CURVED surface f = tau that splits one mesh into a front part (drawn) and an
occluded part (skipped). Scored by render-near-only: front-facing frustum
survivors skipped (S_ff) against covered pixels lost (P), on the definitions of
idea 19 (`occlusion-aware-near-far-split`) whose Phase I modules this flow uses.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

Stages (U1 = idea 1 of the plan; U2-U4 stages are owned by their agents). Stage NAMES are
`labels`, `audit`, ...; the engine numbers their output folders (01_labels, 02_audit, ...):

  01_labels     nosp_svm_surface labels: ID buffers -> .nospvis (triangle + cluster), per mesh
  02_audit      G1c: per-view curved fits (train_svm_surface --per-view) replayed through the
                C++ field vs the planar depth oracle vs S_ceil (nosp_svm_surface audit).
                Full mode: FAIL -> exit 4 (nothing to learn over a plane). PASS -> the
                flow STOPS INCOMPLETE until the owner sets `owner_go_u1b: true` in
                configs/gate.yaml (plan §5 hard stop). Quick mode never decides.
  03_train      conditional field per mesh x split (cap, wedge) x seed, cluster units
  04_export     nosp_svm_surface.onnx per run (+ ONNX vs numpy parity)
  05_eval       nosp_svm_surface eval through the DEPLOYED ONNX on the held-out views
                (kNN restricted to the training views)
  06_query      U2 surface-pruned query (G-Q)             [owned by U2]
  07_bench      U2 net time (G3c)                         [owned by U2]
  08_occluders  U3 lossless occluder selection (G-U3)     [owned by U3]
  09_envelope   U4 baked SH envelopes (G-U4)              [owned by U4]
  10_summary    the ONE deciding stage: G2c over every mesh x split x seed run
                (later phases append their own GateSpecs to GATE_SPECS)

Binary: build/bin/nosp_svm_surface.exe; the environment variable
NOSP_SVM_SURFACE_EXE overrides it (isolated build trees, never the canonical build/).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # noqa: E402

MESHES = {"bunny": "external/3d/bunny.obj.txt", "dragon_res4": "external/3d/dragon_res4.obj.txt"}
BUDGET = 0.0025
P95_CAP, P99_CAP, SFF_FLOOR, DELTA_PP = 0.02, 0.05, 0.15, 10.0

GATE = ("G1c (02_audit, early stop): on every mesh (bunny and dragon_res4) the per-view curved fit must beat the planar "
        f"depth oracle by >= {DELTA_PP:g} pp median S_ff at B = {BUDGET:g} with median P <= B, p95 P <= "
        f"{P95_CAP:g}, p99 P <= {P99_CAP:g} and median S_ff >= {SFF_FLOOR:g}, else FAIL (exit 4, nothing to "
        "learn over a plane). G2c (10_summary): PASS when every mesh x split x seed run of the deployed field "
        f"has median P <= {BUDGET:g}, p95 P <= {P95_CAP:g}, p99 P <= {P99_CAP:g}, median S_ff >= "
        f"{SFF_FLOOR:g}, median S_ff >= the planar depth oracle's and >= both kNN visibility lookups' "
        "(k = 1, 8), all at the global tau; otherwise FAIL. U2-U4 gates (G-Q, G3c, G-U3, G-U4) are added by "
        "their stages.")

GATE_SPECS = {
    "G1c": GateSpec(
        quantifier="every", unit="mesh",
        criteria=(Criterion("median_delta_pp", ">=", DELTA_PP), Criterion("median_P_curve", "<=", BUDGET),
                  Criterion("p95_P_curve", "<=", P95_CAP), Criterion("p99_P_curve", "<=", P99_CAP),
                  Criterion("median_S_curve_view", ">=", SFF_FLOOR)),
        quantifier_phrase="on every mesh (bunny and dragon_res4) the per-view curved fit must beat",
        required_units=("bunny", "dragon_res4"), min_units=2,
        baseline="planar depth oracle (exact max-S depth cut at the same budget, same views)",
        baseline_nested=True, model_scored=False, min_seeds_full=1),
    "G2c": GateSpec(
        quantifier="every", unit="mesh x split x seed",
        criteria=(Criterion("median_P_cond", "<=", BUDGET), Criterion("p95_P_cond", "<=", P95_CAP),
                  Criterion("p99_P_cond", "<=", P99_CAP), Criterion("median_S_cond", ">=", SFF_FLOOR),
                  Criterion("S_minus_plane", ">=", 0.0), Criterion("S_minus_knn", ">=", 0.0)),
        quantifier_phrase="PASS when every mesh x split x seed run",
        min_units=12, baseline="planar depth oracle and kNN visibility lookup (k = 1, 8) on the same views",
        baseline_nested=True, model_scored=True),
}


def exe() -> Path:
    override = os.environ.get("NOSP_SVM_SURFACE_EXE")
    if override:
        p = Path(override)
        if not p.is_file():
            raise Incomplete(f"NOSP_SVM_SURFACE_EXE={override} does not exist")
        return p
    return S.require_binary("nosp_svm_surface.exe", "svm-curved-occlusion-split U1")


def gate_config() -> Dict[str, str]:
    """`key: value` scalars of configs/gate.yaml (no YAML dependency)."""
    out: Dict[str, str] = {}
    for line in (IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" in line and not line.startswith("-"):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def meshes(ctx: Context) -> Dict[str, Path]:
    out = {}
    for name in str(ctx.p["meshes"]).split(","):
        path = fc.REPO / MESHES[name]
        if not path.is_file():
            raise Incomplete(f"{name} is not installed ({path}); see external/3d/DRAGON.md")
        out[name] = path
    return out


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise fc.StepFailed(f"cannot read {path}: {exc}") from exc


# -- 01 labels ----------------------------------------------------------------------

def labels_stage(name: str = "labels") -> Stage:
    def fn(ctx: Context):
        dirs = {}
        for mesh, path in meshes(ctx).items():
            out = ctx.stage_dir / mesh
            fc.run([exe(), "labels", "--mesh", path, "--out-dir", out, "--views", str(ctx.p["views"]),
                    "--resolution", str(ctx.p["resolution"]), "--cluster", str(ctx.p["cluster"]),
                    "--seed", str(ctx.p["orbit_seed"])], log=ctx.stage_dir / f"{mesh}.log")
            dirs[mesh] = str(out)
        return {"label_dirs": dirs}
    return Stage(name, fn, "nosp_svm_surface labels per mesh (triangle + cluster .nospvis)")


# -- 02 audit (G1c) -------------------------------------------------------------------

def audit_stage(name: str = "audit") -> Stage:
    def fn(ctx: Context):
        rows: List[Dict[str, Any]] = []
        lines = ["# G1c curvature headroom", "", "| mesh | S_plane* | S_curve_view | S_ceil | delta pp | "
                 "P med / p95 / p99 | status |", "|---|---|---|---|---|---|---|"]
        for mesh, d in ctx.out["label_dirs"].items():
            labels = Path(d) / "labels_tri.nospvis"
            field = ctx.stage_dir / f"{mesh}_per_view.nospfield"
            args = [fc.PY, fc.TRAINING / "train_svm_surface.py", "--labels", labels, "--out", field,
                    "--mode", "per-view", "--D", str(ctx.p["D"]), "--sigma-x", str(ctx.p["sigma_x"]),
                    "--views-count", str(ctx.p["audit_views"])]
            fc.run(args, log=ctx.stage_dir / f"{mesh}_fit.log")
            out = ctx.stage_dir / mesh
            cmd = [exe(), "audit", "--labels", labels, "--field", field, "--out-dir", out,
                   "--budget", str(BUDGET), "--views-count", str(ctx.p["audit_views"]),
                   "--delta-pp", str(DELTA_PP), "--p95-cap", str(P95_CAP), "--p99-cap", str(P99_CAP),
                   "--sff-floor", str(SFF_FLOOR)]
            fc.run(cmd, log=ctx.stage_dir / f"{mesh}_audit.log")
            s = _json(out / "audit_summary.json")
            rows.append({"unit": mesh, **{k: s.get(k) for k in ("median_delta_pp", "median_P_curve", "p95_P_curve",
                                                                  "p99_P_curve", "median_S_curve_view",
                                                                  "median_S_plane", "median_S_ceil")}})
            lines.append(f"| {mesh} | {s['median_S_plane']:.4f} | {s['median_S_curve_view']:.4f} | "
                         f"{s['median_S_ceil']:.4f} | {s['median_delta_pp']:.2f} | {s['median_P_curve']:.5f} / "
                         f"{s['p95_P_curve']:.5f} / {s['p99_P_curve']:.5f} | |")
        report = ctx.stage_dir / "g1c_summary.md"
        result = GATE_SPECS["G1c"].evaluate(rows, expected=len(rows) if ctx.mode == "quick" else None)
        lines += ["", f"G1c ({ctx.mode}): {result.verdict} -- {result.detail}"]
        if ctx.mode == "quick":
            lines.append("Quick mode: wiring only, never a verdict (rule 5).")
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        for r in rows:
            ctx.metrics[f"g1c_delta_pp_{r['unit']}"] = r["median_delta_pp"]
        if ctx.mode == "full":
            if result.verdict != "PASS":
                raise GateFailed(f"G1c FAIL: {result.detail} (NOTHING TO LEARN over the planar oracle)",
                                 {f"g1c_delta_pp_{r['unit']}": r["median_delta_pp"] for r in rows})
            if gate_config().get("owner_go_u1b", "false").lower() != "true":
                raise Incomplete("G1c PASS; plan §5 hard stop: Phase U1b waits for the owner "
                                 "(set owner_go_u1b: true in configs/gate.yaml)")
        return {"g1c_rows": rows, "g1c_report": str(report)}
    return Stage(name, fn, "G1c: per-view curved fit vs planar depth oracle vs ceiling (early FAIL)")


# -- 03 train / 04 export / 05 eval ---------------------------------------------------

def runs(ctx: Context) -> List[Dict[str, Any]]:
    out = []
    for mesh in ctx.out["label_dirs"]:
        for split in str(ctx.p["splits"]).split(","):
            for seed in [int(s) for s in str(ctx.p["seeds"]).split(",")]:
                out.append({"mesh": mesh, "split": split, "seed": seed,
                            "unit": f"{mesh}/{split}/s{seed}"})
    return out


def train_stage(name: str = "train") -> Stage:
    def fn(ctx: Context):
        made = {}
        for r in runs(ctx):
            d = ctx.stage_dir / r["unit"].replace("/", "_")
            labels = Path(ctx.out["label_dirs"][r["mesh"]]) / "labels_cluster.nospvis"
            fc.run([fc.PY, fc.TRAINING / "train_svm_surface.py", "--labels", labels, "--out", d / "field.nospfield",
                    "--mode", "conditional", "--split", r["split"], "--seed", str(r["seed"]),
                    "--D", str(ctx.p["D"]), "--sigma-x", str(ctx.p["sigma_x"]), "--epochs", str(ctx.p["epochs"]),
                    "--budget", str(BUDGET), "--p95-cap", str(P95_CAP), "--p99-cap", str(P99_CAP)],
                   log=ctx.stage_dir / f"{r['unit'].replace('/', '_')}.log")
            made[r["unit"]] = str(d)
        return {"train_dirs": made}
    return Stage(name, fn, "conditional RFF field per mesh x split x seed (cluster units, global tau on val)")


def export_stage(name: str = "export") -> Stage:
    def fn(ctx: Context):
        onnx = {}
        for r in runs(ctx):
            d = Path(ctx.out["train_dirs"][r["unit"]])
            labels = Path(ctx.out["label_dirs"][r["mesh"]]) / "labels_cluster.nospvis"
            fc.run([fc.PY, fc.TRAINING / "export_svm_surface_onnx.py", "--field", d / "field.nospfield",
                    "--out", d / "nosp_svm_surface.onnx", "--labels", labels],
                   log=ctx.stage_dir / f"{r['unit'].replace('/', '_')}.log")
            onnx[r["unit"]] = str(d / "nosp_svm_surface.onnx")
        return {"onnx_exports": onnx}
    return Stage(name, fn, "nosp_svm_surface.onnx per run (ONNX vs numpy parity <= 1e-5)")


def eval_stage(name: str = "eval") -> Stage:
    def fn(ctx: Context):
        rows = []
        for r in runs(ctx):
            d = Path(ctx.out["train_dirs"][r["unit"]])
            split = _json(d / "split.json")
            if not split["test"]:
                raise Incomplete(f"{r['unit']}: the {r['split']} holdout has no views at this view count")
            labels = Path(ctx.out["label_dirs"][r["mesh"]]) / "labels_cluster.nospvis"
            out = ctx.stage_dir / r["unit"].replace("/", "_")
            fc.run([exe(), "eval", "--labels", labels, "--train-labels", labels, "--field", d / "field.nospfield",
                    "--onnx", ctx.out["onnx_exports"][r["unit"]], "--views", ",".join(map(str, split["test"])),
                    "--train-views", ",".join(map(str, split["train"])), "--budget", str(BUDGET),
                    "--out-dir", out], log=ctx.stage_dir / f"{r['unit'].replace('/', '_')}.log")
            s = _json(out / "eval_summary.json")
            if s.get("source") != "onnx":
                raise fc.StepFailed(f"{r['unit']}: eval did not run the deployed ONNX")
            knn = max(v for v in (s.get("median_S_knn1"), s.get("median_S_knn8")) if v is not None)
            rows.append({"unit": r["unit"], "seed": r["seed"], **{k: s.get(k) for k in (
                "median_P_cond", "p95_P_cond", "p99_P_cond", "median_S_cond", "median_S_plane_star",
                "median_S_ceil", "median_auc", "median_S_knn1", "median_S_knn8", "views")},
                "S_minus_plane": s["median_S_cond"] - s["median_S_plane_star"],
                "S_minus_knn": s["median_S_cond"] - knn,
                "predictions": str(out / "eval_per_view.csv")})
        (ctx.stage_dir / "g2c_rows.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
        return {"g2c_rows": rows}
    return Stage(name, fn, "G2c rows from the deployed ONNX through the C++ field (held-out views)")


# -- 10 summary (the deciding stage) --------------------------------------------------

def summary_stage(name: str = "summary") -> Stage:
    def fn(ctx: Context):
        rows = ctx.out["g2c_rows"]
        result = GATE_SPECS["G2c"].evaluate(rows, expected=len(rows) if ctx.mode == "quick" else None)
        lines = ["# Idea 27 summary", "", f"G2c: {result.verdict} -- {result.detail}", "",
                 "| run | S_cond | P med / p95 / p99 | S_plane* | S_knn1 / 8 | S_ceil | AUC |",
                 "|---|---|---|---|---|---|---|"]
        for r in rows:
            lines.append(f"| {r['unit']} | {r['median_S_cond']:.4f} | {r['median_P_cond']:.5f} / "
                         f"{r['p95_P_cond']:.5f} / {r['p99_P_cond']:.5f} | {r['median_S_plane_star']:.4f} | "
                         f"{r['median_S_knn1']:.4f} / {r['median_S_knn8']:.4f} | {r['median_S_ceil']:.4f} | "
                         f"{r['median_auc']:.3f} |")
        report = ctx.stage_dir / "summary.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix())
    return Stage(name, fn, "G2c decision over every mesh x split x seed run (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPECS,
    params=Params(
        common=dict(meshes="bunny,dragon_res4", cluster=64, orbit_seed=1337, D=256, sigma_x=0.15,
                    splits="cap,wedge"),
        full=dict(views=2048, resolution=512, audit_views=2048, seeds="1337,2024,7", epochs=20),
        quick=dict(views=48, resolution=128, audit_views=16, seeds="1337", epochs=3, D=64),
    ),
    stages=[labels_stage(), audit_stage(), train_stage(), export_stage(), eval_stage(),
            S.not_implemented("query", "U2 surface-pruned query counts and CPU time (G-Q)"),
            S.not_implemented("bench", "U2 net frame time on dragon_res1 rings (G3c, AC power)"),
            S.not_implemented("occluders", "U3 lossless SVM-ranked two-pass occlusion culling (G-U3)"),
            S.not_implemented("envelope", "U4 baked per-node SH visibility envelopes (G-U4)"),
            summary_stage()],
)

if __name__ == "__main__":
    PIPE.main()
