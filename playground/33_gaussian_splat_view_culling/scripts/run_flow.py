"""
Idea 33 -- Gaussian splat view-conditioned depth culling (NOSP-GS).
Plan: .ignore/implementation/plan_gaussian_splat_view_culling.md (§1.2-1.3, Stage 2 Item 7,
Stage 3 "Playground flow", §5). Folder renumbered from 18 (18 is taken).

  run_all.bat --quick     smoke run (16 views, 5k splats, 3 epochs): wiring only, never a result
  run_all.bat --full      full run (512 views x 3 distances): long. --full is required on purpose.
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_dataset ... 06_summary):

  dataset   nosp_splat_datagen generate: bunny surface splats, 256^2, fov 45 deg, oracle sweep
  headroom  G1 from the dataset (pre-check). FAIL -> exit 4, stages 03-06 are not run.
  train     train_splat_cutoff.py (torch missing -> exit 3, INCOMPLETE; never a stand-in model)
  export    validate the ONNX the trainer wrote: checker, provenance, parity, range
  eval      the DEPLOYED ONNX on the held-out views -> predictions CSV (ring order) ->
            nosp_splat_datagen --eval (B0, oracle, B1 ring/teleport, the model's heads)
  summary   G2 + G3 decision (the one deciding stage) and reports/summary.md

Every number reaching a gate is measured: the C++ oracle and evaluator, or the trained
model's own ONNX predictions (PLAYGROUND_RULES.md rule 9).
"""
from __future__ import annotations

import csv
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # noqa: E402

BUNNY = "external/3d/bunny.obj.txt"
DATAGEN_EXE = "nosp_splat_datagen.exe"
GRID_CELLS = 64
PARITY_TOL = 1e-5
ONNX_INPUT = "features"
PRED_METHODS = ("pred_scalar", "pred_grid")
# b1_ring reuses the oracle cutoff of the NEAREST other held-out view by (position, target)
# distance (nosp_splat_datagen --eval, 2026-10-28; before that it was the previous prediction row,
# which is teleport-like because Fibonacci-adjacent ids are not spatial neighbours). Not gated
# (G3 uses b1_teleport only); a rendered ring pose set (plan section 2.2) is still a follow-up.
METHOD_LABEL = {
    "b1_ring": "b1_ring (nearest other held-out view by position + target; not a rendered ring path)",
    "b1_teleport": "b1_teleport (random previous view)",
}
REQUIRED_METHODS = ("full", "b0_frustum", "oracle_scalar", "pred_scalar", "pred_grid", "b1_ring", "b1_teleport")
FAMILIES = {"scalar": ("scalar_splats_cutoff", "scalar_tile_keys"),
            "grid": ("grid_splats_cutoff", "grid_tile_keys")}
FULL_WARNING = ("FULL RUN: 512 views x 3 distances, bunny at 256^2, every view swept over 64 oracle "
                "stations. This is long (the dataset stage is the slowest). Stages resume if interrupted.")

GATE_CONFIG: Dict[str, Any] = json.loads((IDEA / "configs" / "gate.json").read_text(encoding="utf-8"))
G1_MIN = float(GATE_CONFIG["g1_min_reduction"])
G2_PSNR = float(GATE_CONFIG["g2_psnr_db"])
G2_FRAC = float(GATE_CONFIG["g2_min_view_fraction"])
G2_FLOOR = float(GATE_CONFIG["g2_psnr_floor_db"])
G2_ETA = float(GATE_CONFIG["g2_min_mean_eta"])
G3_RED = float(GATE_CONFIG["g3_min_key_reduction"])

GATE = (
    f"G1 headroom (02_headroom, pre-check): at least one family (scalar or grid) must, averaged over the "
    f"dataset's views, remove >= {G1_MIN:.0%} of the frustum-surviving splats and >= {G1_MIN:.0%} of the sorted "
    f"tile keys, else FAIL (exit 4; stages 03-06 do not run). "
    f"G2/G3 (06_summary, decides): at least one method (pred_scalar or pred_grid), on the held-out views and "
    f"through the deployed ONNX, must keep >= {G2_FRAC:.0%} of views at >= {G2_PSNR:g} dB with none below "
    f"{G2_FLOOR:g} dB, reach a mean eta >= {G2_ETA:.2f} of the oracle's removed tile keys, remove >= "
    f"{G3_RED:.0%} of tile keys relative to b0_frustum, and use fewer tile keys than b1_teleport."
)

GATE_SPECS = {
    "G1": GateSpec(
        quantifier="any", unit="family",
        criteria=(Criterion("mean_reduction_splats", ">=", G1_MIN),
                  Criterion("mean_reduction_keys", ">=", G1_MIN)),
        quantifier_phrase="at least one family", min_units=2,
        baseline="no cutoff: the frustum-surviving splats and their sorted tile keys",
        model_scored=False),
    "G23": GateSpec(
        quantifier="any", unit="method",
        criteria=(Criterion("frac_views_at_g2_psnr", ">=", G2_FRAC),
                  Criterion("min_psnr_db", ">=", G2_FLOOR),
                  Criterion("mean_eta", ">=", G2_ETA),
                  Criterion("key_reduction_vs_b0", ">=", G3_RED),
                  Criterion("beats_b1_teleport", ">=", 1)),
        quantifier_phrase="at least one method", min_units=2,
        baseline="b0_frustum (G3 reduction), b1_teleport (G3 comparison), oracle_scalar (eta reference)",
        model_scored=True),
}


def _num(x: Optional[float]) -> Optional[float]:
    """JSON-safe number: NaN becomes null."""
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


def _mean(values: Sequence[Optional[float]]) -> float:
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    return sum(vals) / len(vals) if vals else float("nan")


def _read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _splat_binary() -> Path:
    return fc.BIN / DATAGEN_EXE


def _datagen(ctx: Context, args: List[Any], log_name: str) -> None:
    """Run nosp_splat_datagen (generation or --eval). The tool verifies the canonical bunny
    SHA-256 itself, so no --mesh is passed. Exit codes: 2 = asset missing (Incomplete);
    5 = tile-key buffer overflow (ERROR); 6 = degenerate or unscored view (ERROR)."""
    exe = S.require_binary(DATAGEN_EXE, "splat-view-culling (plan Stage 2 Item 6)")
    log = ctx.stage_dir / f"{log_name}.log"
    proc = fc.run([exe, *args], log=log, ok_codes=(0, 2, 5, 6))
    if proc.returncode == 2:
        raise Incomplete(f"{DATAGEN_EXE} exit 2: an input asset is missing (see {log})")
    if proc.returncode == 5:
        raise fc.StepFailed(f"{DATAGEN_EXE} exit 5: tile-key buffer overflow (see {log})")
    if proc.returncode == 6:
        raise fc.StepFailed(f"{DATAGEN_EXE} exit 6: a degenerate or unscored view (see {log})")


def _mesh_check() -> None:
    """Existence check only: the path is not passed to the tool (it checks the canonical SHA-256)."""
    path = fc.REPO / BUNNY
    if not path.is_file():
        raise Incomplete(f"bunny asset missing ({path}); the flow has no geometry to measure")


# -- 01 dataset -----------------------------------------------------------------------

def dataset_stage(name: str = "dataset") -> Stage:
    def fn(ctx: Context):
        if ctx.dataset_override is not None:
            csv_path = ctx.dataset_override.resolve()
            if not csv_path.is_file():
                raise fc.StepFailed(f"--dataset not found: {csv_path}")
            print(f"using existing dataset: {csv_path}")
            return {"dataset": str(csv_path)}
        p = ctx.p
        _mesh_check()
        if ctx.mode == "quick":
            # Smoke settings are the tool's own (16 views, 5000 splats, res 128, 16 stations).
            args: List[Any] = ["--out", ctx.stage_dir, "--smoke"]
        else:
            args = ["--out", ctx.stage_dir, "--splats", p["splats"], "--views", p["views"],
                    "--distances", p["distances"], "--res", p["res"], "--stations", p["stations"],
                    "--psnr-floor", p["psnr_floor_db"], "--seed", p["seed"]]
        _datagen(ctx, args, "datagen")
        csv_path = ctx.stage_dir / "splat_dataset.csv"
        if not csv_path.is_file():
            raise fc.StepFailed(f"{DATAGEN_EXE} exited 0 but wrote no {csv_path.name}")
        return {"dataset": str(csv_path)}
    return Stage(name, fn, "nosp_splat_datagen: bunny splats, oracle cutoffs, PSNR, counters")


# -- 02 headroom (G1) -----------------------------------------------------------------

def _reductions(rows: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Per view and family: 1 - cutoff/full for splats and tile keys (None when the full count is 0)."""
    out = []
    for r in rows:
        fs, ft = float(r["full_splats_frustum"]), float(r["full_tile_keys"])
        rec: Dict[str, Any] = {"shell": r["shell"], "density": r["splat_count"]}
        for fam, (cs_col, ck_col) in FAMILIES.items():
            rec[f"{fam}_splats"] = (1.0 - float(r[cs_col]) / fs) if fs > 0 else None
            rec[f"{fam}_keys"] = (1.0 - float(r[ck_col]) / ft) if ft > 0 else None
        out.append(rec)
    return out


def headroom_stage(name: str = "headroom") -> Stage:
    def fn(ctx: Context):
        rows = _reductions(_read_csv(Path(ctx.out["dataset"])))
        if not rows:
            raise fc.StepFailed("the dataset has no rows")
        groups: Dict[tuple, List[Dict[str, Any]]] = {}
        for r in rows:
            for fam in FAMILIES:
                groups.setdefault((fam, r["shell"], r["density"]), []).append(r)
        table = [{"family": fam, "distance_shell": shell, "density_splats": dens, "views": len(rs),
                  "mean_reduction_splats": _num(_mean([r[f"{fam}_splats"] for r in rs])),
                  "mean_reduction_keys": _num(_mean([r[f"{fam}_keys"] for r in rs]))}
                 for (fam, shell, dens), rs in sorted(groups.items())]
        g1_rows = [{"unit": fam,
                    "mean_reduction_splats": _mean([r[f"{fam}_splats"] for r in rows]),
                    "mean_reduction_keys": _mean([r[f"{fam}_keys"] for r in rows])}
                   for fam in FAMILIES]
        result = GATE_SPECS["G1"].evaluate(g1_rows, expected=len(FAMILIES))
        metrics = {}
        for row in g1_rows:
            metrics[f"g1_mean_red_splats_{row['unit']}"] = _num(row["mean_reduction_splats"])
            metrics[f"g1_mean_red_keys_{row['unit']}"] = _num(row["mean_reduction_keys"])
        ctx.metrics.update({k: v for k, v in metrics.items() if v is not None})

        lines = ["# Idea 33 G1 headroom (from the dataset)", "",
                 f"Gate: {result.detail}", f"**G1: {result.verdict}**", "",
                 "Reduction = 1 - cutoff count / frustum-surviving count, mean over views "
                 "(views with a zero denominator are skipped).", "",
                 "| family | distance shell | density (splats) | views | mean red. splats | mean red. keys |",
                 "|---|---|---:|---:|---:|---:|"]
        lines += [f"| {t['family']} | {t['distance_shell']} | {t['density_splats']} | {t['views']} | "
                  f"{t['mean_reduction_splats']:.4f} | {t['mean_reduction_keys']:.4f} |"
                  if t["mean_reduction_splats"] is not None and t["mean_reduction_keys"] is not None
                  else f"| {t['family']} | {t['distance_shell']} | {t['density_splats']} | {t['views']} | n/a | n/a |"
                  for t in table]
        report = ctx.stage_dir / "headroom.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        if result.verdict != "PASS":
            raise GateFailed(f"G1 headroom FAIL: {result.detail} (nothing to learn: no cutoff family removes "
                             "enough work on this dataset)", {k: v for k, v in metrics.items() if v is not None})
        return {"headroom_rows": table, "g1_rows": g1_rows,
                "g1": {"verdict": result.verdict, "detail": result.detail},
                "headroom_report": str(report)}
    return Stage(name, fn, "G1 headroom per family x distance x density (early FAIL -> exit 4)")


# -- 03 train ---------------------------------------------------------------------------

def train_stage(name: str = "train") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        cmd: List[Any] = [fc.PY, fc.TRAINING / "train_splat_cutoff.py", "--dataset", ctx.out["dataset"],
                          "--out", ctx.stage_dir, "--epochs", p["epochs"], "--seed", p["seed"]]
        if ctx.mode == "quick":
            cmd.append("--smoke")
        proc = fc.run(cmd, cwd=fc.TRAINING, log=ctx.stage_dir / "train.log", ok_codes=(0, 3))
        if proc.returncode == 3:
            raise Incomplete("train_splat_cutoff.py exit 3: torch, onnx or onnxruntime is missing in "
                             "tools/training/.venv; no model and no predictions (rule 9)")
        return {"model_report": str(ctx.stage_dir / "model_report.json"),
                "split_file": str(ctx.stage_dir / "split.json"),
                "onnx_trained": str(ctx.stage_dir / "splat_cutoff.onnx"),
                "parity_ref": str(ctx.stage_dir / "parity_ref.npz")}
    return Stage(name, fn, "train_splat_cutoff.py: pose-to-cutoff ResMLP, asymmetric SmoothL1, margins, ONNX")


# -- 04 export -------------------------------------------------------------------------

def export_stage(name: str = "export") -> Stage:
    def fn(ctx: Context):
        try:
            import numpy as np
            import onnx
            import onnxruntime as ort
        except ImportError as exc:
            raise Incomplete(f"{exc}: the flow cannot validate the ONNX, so it cannot run the model")
        from onnx_provenance import KEY_DATASET  # noqa: E402  (tools/training is on sys.path)

        src = Path(ctx.out["onnx_trained"])
        if not src.is_file():
            raise fc.StepFailed(f"trainer wrote no {src.name}")
        dst = ctx.stage_dir / "splat_cutoff.onnx"
        shutil.copyfile(src, dst)
        onnx.checker.check_model(str(dst))
        model = onnx.load(str(dst), load_external_data=False)
        props = {pr.key: pr.value for pr in model.metadata_props}
        if props.get(KEY_DATASET) != fc.sha256_file(Path(ctx.out["dataset"])):
            raise fc.StepFailed("the ONNX is not bound to this dataset (nosp.dataset_sha256 differs)")
        report = json.loads(Path(ctx.out["model_report"]).read_text(encoding="utf-8"))
        median = float(report["median_distance"])
        if abs(float(props.get("nosp.median_distance", "nan")) - median) > 0.0:
            raise fc.StepFailed("the ONNX's median distance differs from the trainer's report")

        ref = np.load(ctx.out["parity_ref"])
        n = int(ref["features"].shape[0])
        sess = ort.InferenceSession(str(dst), providers=["CPUExecutionProvider"])
        got_s, got_g = sess.run(["t_scalar", "t_grid"], {ONNX_INPUT: ref["features"]})
        if got_s.shape != (n, 1) or got_g.shape != (n, GRID_CELLS):
            raise fc.StepFailed(f"ONNX output shapes {got_s.shape}, {got_g.shape}; expected ({n}, 1), ({n}, {GRID_CELLS})")
        finite = bool(np.all(np.isfinite(got_s)) and np.all(np.isfinite(got_g)))
        in_range = bool(float(got_s.min()) >= 0.0 and float(got_s.max()) <= 1.0
                        and float(got_g.min()) >= 0.0 and float(got_g.max()) <= 1.0)
        err = max(float(np.max(np.abs(got_s - ref["t_scalar"]))), float(np.max(np.abs(got_g - ref["t_grid"]))))
        if not finite or not in_range:
            raise fc.StepFailed("the ONNX produced non-finite values or values outside [0, 1]")
        if err > PARITY_TOL:
            raise fc.StepFailed(f"ONNX parity: max abs error {err:.3g} > {PARITY_TOL:g} against the trainer")
        ctx.metrics["onnx_parity_max_abs_err"] = err
        return {"onnx": str(dst), "onnx_sha256": fc.sha256_file(dst), "median_distance": median,
                "onnx_parity_max_abs_err": err}
    return Stage(name, fn, "ONNX validation: checker, provenance binding, shapes, range, parity with trainer")


# -- 05 eval (deployed ONNX -> C++ evaluator) -------------------------------------------

def eval_stage(name: str = "eval") -> Stage:
    def fn(ctx: Context):
        import numpy as np
        import predict_onnx as po  # _shared: run_onnx + the bound-dataset check
        import train_splat_cutoff as tsc  # tools/training: pose features, the same as the trainer's

        p = ctx.p
        dataset = Path(ctx.out["dataset"])
        onnx_path = Path(ctx.out["onnx"])
        held_out = np.array(json.loads(Path(ctx.out["split_file"]).read_text(encoding="utf-8"))["test"],
                            dtype=np.int64)
        data = tsc.load_rows(dataset)
        idx = np.flatnonzero(np.isin(data["view_id"], held_out))  # row order = ring order
        if idx.size != held_out.size or idx.size == 0:
            raise fc.StepFailed(f"held-out views not all found in the dataset ({idx.size}/{held_out.size})")
        feats = tsc.pose_features(data["pos"][idx], data["tgt"][idx], data["up"][idx],
                                  float(ctx.out["median_distance"]))
        outs = po.run_onnx(onnx_path, {ONNX_INPUT: feats})
        t_s = np.asarray(outs["t_scalar"], dtype=np.float64).reshape(-1)
        t_g = np.asarray(outs["t_grid"], dtype=np.float64)
        if t_s.shape[0] != idx.size or t_g.shape != (idx.size, GRID_CELLS):
            raise fc.StepFailed(f"deployed ONNX returned {t_s.shape}, {t_g.shape} for {idx.size} views")
        if not (np.all(np.isfinite(t_s)) and np.all(np.isfinite(t_g))):
            raise fc.StepFailed("deployed ONNX returned non-finite predictions")

        pred_csv = ctx.stage_dir / "predictions.csv"
        with pred_csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["view_id", "t_scalar_pred"] + [f"t_grid_pred_{i:02d}" for i in range(GRID_CELLS)])
            for k, vid in enumerate(data["view_id"][idx]):
                w.writerow([int(vid), f"{t_s[k]:.9g}"] + [f"{v:.9g}" for v in t_g[k]])

        eval_dir = ctx.stage_dir / "eval"
        _mesh_check()
        # Same settings as generation: --smoke in quick mode, explicit splats/res in full mode.
        eval_args: List[Any] = ["--eval", "--dataset", dataset, "--predictions", pred_csv, "--out", eval_dir]
        eval_args += ["--smoke"] if ctx.mode == "quick" else ["--splats", p["splats"], "--res", p["res"]]
        _datagen(ctx, eval_args, "eval")
        eval_csv = eval_dir / "eval.csv"
        if not eval_csv.is_file():
            raise fc.StepFailed(f"{DATAGEN_EXE} --eval wrote no eval.csv")
        rows = _read_csv(eval_csv)
        counts: Dict[str, int] = {}
        for r in rows:
            counts[r["method"]] = counts.get(r["method"], 0) + 1
        missing = [m for m in REQUIRED_METHODS if counts.get(m, 0) != idx.size]
        if missing:
            raise fc.StepFailed(f"eval.csv does not hold {idx.size} rows for {missing}")
        teleport_rows = counts["b1_teleport"]  # teleport check: every held-out view has its random previous view

        prov = {"csv": str(pred_csv), "onnx": str(onnx_path), "mode": "splat_cutoff_v1",
                "rows": int(idx.size), "model_sha256": fc.sha256_file(onnx_path),
                "train_dataset_sha256": po.train_dataset_sha(onnx_path),
                "eval_dataset_sha256": fc.sha256_file(dataset)}
        return {"eval_csv": str(eval_csv), "predictions": str(pred_csv), "held_out_views": int(idx.size),
                "teleport_check": {"b1_teleport_rows": int(teleport_rows), "held_out_views": int(idx.size),
                                   "passed": teleport_rows == idx.size},
                "prediction_provenance": [prov]}
    return Stage(name, fn, "deployed ONNX on held-out views -> predictions CSV -> nosp_splat_datagen --eval")


# -- 06 summary (the deciding stage) ----------------------------------------------------

def _eval_table(path: Path) -> Dict[str, Dict[int, Dict[str, str]]]:
    table: Dict[str, Dict[int, Dict[str, str]]] = {}
    for r in _read_csv(path):
        table.setdefault(r["method"], {})[int(r["view_id"])] = r
    return table


def _method_stats(table, view_ids: List[int]) -> Dict[str, Dict[str, Any]]:
    b0 = table["b0_frustum"]
    orc = table["oracle_scalar"]
    keys_b0_sum = sum(float(b0[v]["tile_keys"]) for v in view_ids)
    stats: Dict[str, Dict[str, Any]] = {}
    for m in REQUIRED_METHODS:
        psnr = [float(table[m][v]["psnr"]) for v in view_ids]
        keys = [float(table[m][v]["tile_keys"]) for v in view_ids]
        etas = []
        for v in view_ids:
            removed_oracle = float(b0[v]["tile_keys"]) - float(orc[v]["tile_keys"])
            if removed_oracle > 0:
                etas.append((float(b0[v]["tile_keys"]) - float(table[m][v]["tile_keys"])) / removed_oracle)
        finite = sorted(p for p in psnr if math.isfinite(p))
        stats[m] = {
            "views": len(view_ids),
            "frac_views_at_g2_psnr": sum(1 for p in psnr if p >= G2_PSNR) / len(psnr),
            "min_psnr_db": min(psnr),
            "median_psnr_db": _pct(finite, 50.0),
            "p05_psnr_db": _pct(finite, 5.0),
            "mean_psnr_db": _mean(finite),
            "tile_keys_sum": sum(keys),
            "key_reduction_vs_b0": (1.0 - sum(keys) / keys_b0_sum) if keys_b0_sum > 0 else float("nan"),
            "mean_eta": _mean(etas),
            "eta_views": len(etas),
        }
    tele = stats["b1_teleport"]["tile_keys_sum"]
    for m in PRED_METHODS:
        stats[m]["beats_b1_teleport"] = 1 if stats[m]["tile_keys_sum"] < tele else 0
    return stats


def _pct(values: List[float], q: float) -> float:
    if not values:
        return float("nan")
    k = (len(values) - 1) * q / 100.0
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def summary_stage(name: str = "summary") -> Stage:
    def fn(ctx: Context):
        table = _eval_table(Path(ctx.out["eval_csv"]))
        view_ids = sorted(table["b0_frustum"].keys())
        stats = _method_stats(table, view_ids)
        g23_rows = [{"unit": m,
                     "frac_views_at_g2_psnr": stats[m]["frac_views_at_g2_psnr"],
                     "min_psnr_db": stats[m]["min_psnr_db"],
                     "mean_eta": stats[m]["mean_eta"],
                     "key_reduction_vs_b0": stats[m]["key_reduction_vs_b0"],
                     "beats_b1_teleport": stats[m]["beats_b1_teleport"]} for m in PRED_METHODS]
        result = GATE_SPECS["G23"].evaluate(g23_rows, expected=len(PRED_METHODS))
        for m in PRED_METHODS:
            ctx.metrics[f"{m}_frac_views_40db"] = _num(stats[m]["frac_views_at_g2_psnr"])
            ctx.metrics[f"{m}_min_psnr_db"] = _num(stats[m]["min_psnr_db"])
            ctx.metrics[f"{m}_mean_eta"] = _num(stats[m]["mean_eta"])
            ctx.metrics[f"{m}_key_reduction_vs_b0"] = _num(stats[m]["key_reduction_vs_b0"])

        report = ctx.root / "reports" / "summary.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        g1 = ctx.out.get("g1", {})
        lines = [
            f"# Idea 33 summary ({ctx.mode} run): Gaussian splat view culling", "",
            "**Scope.** Measured on bunny-derived splats at 256^2 and fov 45 deg. Bunny surface splats are "
            "opaque thin discs; G1 on the bunny does not support a claim about real 3DGS captures.", "",
            f"**Verdict (G2/G3, deciding): {result.verdict}.** {result.detail}", "",
            f"G1 headroom (pre-check): {g1.get('verdict', 'n/a')}. {g1.get('detail', '')}", "",
            "eta = (b0_frustum keys - method keys) / (b0_frustum keys - oracle_scalar keys), per view, "
            "mean over views where the oracle removes keys. Reductions in keys are aggregate over the "
            "held-out views.", "",
            "## G2 / G3 per predictor head", "",
            "| method | views at >= 40 dB | min PSNR (dB) | mean eta | key reduction vs b0 | fewer keys than b1_teleport | pass |",
            "|---|---:|---:|---:|---:|---|---|"]
        for row in g23_rows:
            ok = row["unit"] not in result.failing_units
            lines.append(f"| {row['unit']} | {row['frac_views_at_g2_psnr']:.4f} | {row['min_psnr_db']:.3f} | "
                         f"{row['mean_eta']:.4f} | {row['key_reduction_vs_b0']:.4f} | "
                         f"{'yes' if row['beats_b1_teleport'] else 'no'} | {'yes' if ok else 'no'} |")
        lines += ["", "## Methods (held-out views)", "",
                  "b1_ring reuses the oracle cutoff of the nearest other held-out view (position + target), "
                  "a nearest-pose baseline rather than a rendered ring path. It is reported and not gated. "
                  "A rendered ring pose set is a recorded follow-up.", "",
                  "| method | mean PSNR | median | p05 | min | views >= 40 dB | tile keys (sum) | key red. vs b0 | mean eta |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for m in REQUIRED_METHODS:
            s = stats[m]
            lines.append(f"| {METHOD_LABEL.get(m, m)} | {s['mean_psnr_db']:.2f} | {s['median_psnr_db']:.2f} | {s['p05_psnr_db']:.2f} | "
                         f"{s['min_psnr_db']:.2f} | {s['frac_views_at_g2_psnr']:.4f} | {s['tile_keys_sum']:.0f} | "
                         f"{s['key_reduction_vs_b0']:.4f} | {s['mean_eta']:.4f} |")
        lines += ["", f"Held-out views: {len(view_ids)}. Teleport check: "
                  f"{ctx.out.get('teleport_check', {}).get('b1_teleport_rows', 'n/a')} b1_teleport rows "
                  f"(passed: {ctx.out.get('teleport_check', {}).get('passed', 'n/a')}).", "",
                  "## G1 headroom per family x distance x density", ""]
        head_md = Path(ctx.out["headroom_report"]).read_text(encoding="utf-8").splitlines()
        lines += [ln for ln in head_md if ln.startswith("|")]
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        note = f"G1 {g1.get('verdict', 'n/a')}; {ctx.out.get('onnx_parity_max_abs_err', 'n/a')} ONNX parity"
        return {**ctx.decide_gate(result, report="reports/summary.md", note=note),
                "summary_methods": stats, "summary_report": str(report)}
    return Stage(name, fn, "G2/G3 decision over the held-out views (GateSpec) + reports/summary.md")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPECS,
    params=Params(
        common=dict(res=256, seed=1337, stations=64, psnr_floor_db=40.0, epochs=200),
        full=dict(views=512, distances="1.5,2.5,4", splats=50000),
        quick=dict(views=16, distances="2,3", splats=5000, epochs=3),
    ),
    stages=[dataset_stage(), headroom_stage(), train_stage(), export_stage(), eval_stage(), summary_stage()],
)


def _main(argv: List[str]) -> int:
    full, quick = "--full" in argv, "--quick" in argv
    introspect = "--list" in argv or "--describe-gate" in argv
    if full and quick:
        print("use --quick (smoke) or --full (long), not both", flush=True)
        return 1
    if not introspect and not (full or quick):
        print("usage: run_all.bat --quick | --full   (--full is required for the long run; --list shows the stages)",
              flush=True)
        return 1
    if not introspect and not _splat_binary().is_file():
        print(f"[playground] build not found: {_splat_binary()}", flush=True)
        print("[playground] build first:  cmake --build build --config Release --target nosp_splat_datagen", flush=True)
        return 2
    if full:
        print(FULL_WARNING, flush=True)
    PIPE.main([a for a in argv if a != "--full"])  # raises SystemExit with the verdict's exit code
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
