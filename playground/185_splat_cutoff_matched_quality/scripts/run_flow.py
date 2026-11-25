"""Idea 185 -- splat cutoff retry at matched quality (retry of loser idea 33).

  run_all.bat --quick     smoke run on idea 33's quick dataset: wiring only, never a result
  run_all.bat --full      full run on idea 33's full dataset (long; --full is required on purpose)
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_dataset_check ... 08_summary):

  dataset_check    33's splat_dataset.csv, read only: sha256 against its sidecar and the pin (full)
  features_split   pose features (features.py), direction-grouped splits (splits.py), train median distance
  baselines        base_const, base_teleport, base_table with their margins on calibration (baselines.py)
  train            pinball training on the GPU only (train_pinball.py); BLOCKED (exit 3) without CUDA
  calibrate_export margins, deployed ONNX, parity, test predictions on the CPU, batch 1 (calibrate.py)
  infer_cost       single-pose latency: the ONNX (CPU, batch 1) and the pose table (numpy); reported only
  eval             4 runs of nosp_splat_datagen --eval on the test views (model, 3 baselines)
  summary          gate A decision (gate_math.py) and reports/summary.md

Every network stage runs where its answer is used: training on the GPU, the rest on the CPU, declared in
configs/flow.json (cpu_network_work). Scores come from the C++ evaluator's renders, never from a table.
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = IDEA.parent / "_shared"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402
import timeouts as TO  # noqa: E402
import features as FT  # noqa: E402
import splits as SP  # noqa: E402
import baselines as BL  # noqa: E402
import calibrate as CB  # noqa: E402
import gate_math as GM  # noqa: E402
import report as RP  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

FLOW: Dict[str, Any] = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
DATAGEN = "nosp_splat_datagen.exe"
EVAL_RUNS = ("model", "base_const", "base_teleport", "base_table")
CPU_NETWORK_STAGES = {item["stage"] for item in FLOW["cpu_network_work"]}
FULL_WARNING = ("FULL RUN: idea 33's full dataset (512 directions x 3 distances), 309 test views, 15 fits on the "
                "GPU. Long. Stages resume if interrupted.")
GATE_TEXT = (
    "Gate A (owner's choice 2026-11-25). Quality: at least one network arm (pred_scalar or pred_grid) keeps at "
    "least 99% of the test views at 40 dB or more, with none below 35 dB, on rendered PSNR. It removes at least "
    "15% of tile keys against no cutoff (b0_frustum). It uses at least 5% fewer tile keys than each of base_const, "
    "base_teleport and base_table, which get the same margin procedure. Eta is reported, not gated. The test set "
    "is the direction-grouped split. PASS when at least one network arm meets all of this."
)


def _limit(stage: str) -> float:
    return float(FLOW["stages"][stage]["timeout_seconds"])


def _require_declared(stage: str) -> None:
    if stage not in CPU_NETWORK_STAGES:
        raise Incomplete(f"BLOCKED: {stage}: network work on the CPU is not declared in configs/flow.json")


def limited(name: str, fn: Callable[[Context], Dict[str, Any]]) -> Callable[[Context], Dict[str, Any]]:
    """Wrap a stage so that its wall time is checked against configs/flow.json (in-process stages)."""
    def inner(ctx: Context) -> Dict[str, Any]:
        t0 = time.time()
        out = fn(ctx)
        TO.check_elapsed(name, t0, _limit(name))
        return out
    return inner


def _read_eval(path: Path) -> Dict[str, Dict[int, Dict[str, str]]]:
    table: Dict[str, Dict[int, Dict[str, str]]] = {}
    with path.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            table.setdefault(r["method"], {})[int(r["view_id"])] = r
    return table


def _col(tab: Dict[str, Dict[int, Dict[str, str]]], method: str, ids: List[int], field: str = "tile_keys") -> List[float]:
    return [float(tab[method][v][field]) for v in ids]


def _psnr(tab: Dict[str, Dict[int, Dict[str, str]]], method: str, ids: List[int]) -> List[float]:
    return [float(tab[method][v]["psnr"]) for v in ids]


# -- 01 dataset_check ----------------------------------------------------------------------

def stage_dataset_check(ctx: Context) -> Dict[str, Any]:
    path = fc.REPO / FLOW["dataset"][ctx.mode]
    if not path.is_file():
        raise Incomplete(f"idea 33 {ctx.mode} dataset not found: {path} (run idea 33 first; it is read only here)")
    sha = fc.sha256_file(path)
    sidecar = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    if sidecar.get("dataset_csv_sha256") != sha:
        raise fc.StepFailed(f"{path.name} sha256 {sha} differs from its sidecar {sidecar.get('dataset_csv_sha256')}")
    if ctx.mode == "full" and sha != FLOW["dataset"]["full_pinned_sha256"]:
        raise fc.StepFailed(f"full dataset sha256 {sha} is not the pinned value in configs/flow.json")
    with path.open(encoding="utf-8") as fh:
        rows = sum(1 for _ in fh) - 1
    if ctx.mode == "full" and rows != int(FLOW["dataset"]["full_rows"]):
        raise fc.StepFailed(f"full dataset has {rows} rows, expected {FLOW['dataset']['full_rows']}")
    binary = fc.BIN / DATAGEN
    if not binary.is_file():
        raise Incomplete(f"build first: {binary} is missing (cmake --build build --config Release --target "
                         "nosp_splat_datagen)")
    return {"dataset": str(path), "dataset_sha256": sha, "rows": rows, "datagen": str(binary)}


# -- 02 features_split -------------------------------------------------------------------------

def stage_features_split(ctx: Context) -> Dict[str, Any]:
    dataset = Path(ctx.out["dataset"])
    table = SP.load_table(dataset)
    pos, tgt = table["pos"], table["tgt"]
    vps = int(json.loads(dataset.with_suffix(".json").read_text(encoding="utf-8"))["views_per_shell"])
    groups, n_groups = SP.direction_groups(table["view_id"], vps)
    n_shells = len(set(table["shell"].tolist()))
    try:
        SP.check_twins(groups, n_groups, n_shells, pos, tgt)
    except ValueError as exc:
        raise fc.StepFailed(f"direction twins: {exc}") from exc
    sizes = SP.resolve_sizes(n_groups, ctx.p["split_groups"])
    name_of = SP.split_assign_groups(n_groups, sizes, int(ctx.p["split_seed"]))
    names = name_of[groups]
    dist = np.linalg.norm(pos - tgt, axis=1)
    idx: Dict[str, np.ndarray] = {}
    for k in SP.SPLITS:
        idx[k] = SP.sorted_rows(np.flatnonzero(names == k), table["view_id"])
        if idx[k].size == 0:
            raise fc.StepFailed(f"split {k} is empty")
    median = float(np.median(dist[idx["train"]]))
    feats = FT.pose_features(pos, tgt, table["up"], median)
    unit, _ = FT.unit_direction(pos, tgt)
    cap = SP.cap_flags(pos, tgt, float(ctx.p["cap_half_angle_deg"]))
    _, shell_code = np.unique(table["shell"], return_inverse=True)
    arrays = ctx.stage_dir / "arrays.npz"
    np.savez(arrays, view_id=table["view_id"], features=feats, pos=pos, tgt=tgt, up=table["up"],
             t_scalar=table["t_scalar"],
             t_grid=table["t_grid"], unit_dir=unit, shell_code=shell_code.reshape(-1), cap=cap, group=groups,
             idx_train=idx["train"], idx_selection=idx["selection"], idx_calibration=idx["calibration"],
             idx_test=idx["test"])
    split_info = {
        "groups": n_groups, "shells": n_shells, "sizes_directions": sizes, "median_distance": median,
        "rows": {k: int(v.size) for k, v in idx.items()},
        "cap_rows": {k: int(cap[v].sum()) for k, v in idx.items()},
        "view_ids": {k: [int(table["view_id"][i]) for i in v] for k, v in idx.items()},
        "cap_test_view_ids": [int(table["view_id"][i]) for i in idx["test"] if cap[i]],
    }
    split_file = ctx.stage_dir / "split.json"
    split_file.write_text(json.dumps(split_info, indent=2), encoding="utf-8")
    return {"arrays": str(arrays), "split_file": str(split_file), "median_distance": median,
            "rows": split_info["rows"], "cap_rows": split_info["cap_rows"], "groups": n_groups}


# -- 03 baselines -------------------------------------------------------------------------------

def stage_baselines(ctx: Context) -> Dict[str, Any]:
    arrs = dict(np.load(ctx.out["arrays"]))
    arms = BL.build_arms(arrs, float(ctx.p["level"]))
    te = arrs["idx_test"]
    view = arrs["view_id"][te]
    paths: Dict[str, str] = {}
    margins: Dict[str, float] = {}
    for name in BL.ARM_NAMES:
        path = ctx.stage_dir / f"pred_{name}.csv"
        CB.write_predictions_csv(path, view, np.asarray(arms[name]["final_test"]))
        paths[name] = str(path)
        margins[name] = float(arms[name]["margin"])
    return {"baseline_csv": paths, "baseline_margins": margins, "test_rows": int(te.size)}


# -- 04 train (GPU) ----------------------------------------------------------------------------

def stage_train(ctx: Context) -> Dict[str, Any]:
    _require_declared("train")
    stage = ctx.stage_dir
    cmd = [fc.PY, "-B", SCRIPTS / "train_pinball.py", "--arrays", ctx.out["arrays"], "--out", stage,
           "--taus", ",".join(str(t) for t in ctx.p["taus"]), "--seeds", ",".join(str(s) for s in ctx.p["seeds"]),
           "--hidden", ",".join(str(h) for h in ctx.p["hidden"]), "--lr", str(ctx.p["lr"]),
           "--epochs", str(ctx.p["epochs"]), "--patience", str(ctx.p["patience"]),
           "--level", str(ctx.p["level"])]
    log = stage / "train.log"
    proc = TO.run_timed(cmd, timeout_s=_limit("train"), log=log, ok_codes=(0, 3))
    if proc.returncode == 3:
        tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()[-1:] or ["?"]
        raise Incomplete(f"BLOCKED: train: no CUDA training; the flow never falls back to the CPU ({tail[0]})")
    sel = json.loads((stage / "selection.json").read_text(encoding="utf-8"))
    return {"selection": str(stage / "selection.json"), "chosen": sel["chosen"],
            "chosen_ckpt": str(stage / sel["chosen"]["file"]), "rule": sel["rule"],
            "train_device": sel["device"]}


# -- 05 calibrate_export (CPU) -----------------------------------------------------------------

def stage_calibrate_export(ctx: Context) -> Dict[str, Any]:
    _require_declared("calibrate_export")
    cmd = [fc.PY, "-B", SCRIPTS / "calibrate.py", "--arrays", ctx.out["arrays"], "--ckpt", ctx.out["chosen_ckpt"],
           "--dataset", ctx.out["dataset"], "--hidden", ",".join(str(h) for h in ctx.p["hidden"]),
           "--level", str(ctx.p["level"]), "--out", ctx.stage_dir]
    proc = TO.run_timed(cmd, timeout_s=_limit("calibrate_export"), log=ctx.stage_dir / "calibrate.log",
                        ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete("BLOCKED: calibrate_export: torch or onnxruntime is missing; no ONNX and no predictions")
    res = json.loads((ctx.stage_dir / "calibrate.json").read_text(encoding="utf-8"))
    ctx.metrics["onnx_parity_max_abs_err"] = float(res["parity_max_abs_err"])
    for k, v in res["margins"].items():
        ctx.metrics[f"margin_{k}"] = float(v)
    return {"onnx": res["onnx"], "onnx_sha256": res["onnx_sha256"], "margins": res["margins"],
            "parity_max_abs_err": res["parity_max_abs_err"], "model_csv": res["predictions_csv"]}


# -- 06 infer_cost (CPU, reported) -------------------------------------------------------------

def _end_to_end_latency(onnx_path: Path, arrs: Dict[str, Any], test: np.ndarray, median: float,
                        warmup: int) -> Dict[str, Any]:
    """One pose at a time: build the 30 features from the pose, then run the ONNX (CPU, batch 1). Timed together."""
    import onnxruntime as ort

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    pos, tgt, up = arrs["pos"], arrs["tgt"], arrs["up"]

    def one(i: int) -> None:
        f = FT.pose_features(pos[i:i + 1], tgt[i:i + 1], up[i:i + 1], median)
        sess.run(["t_scalar", "t_grid"], {"features": f})

    for i in test[:max(0, warmup)]:
        one(int(i))
    times = []
    for i in test:
        t0 = time.perf_counter_ns()
        one(int(i))
        times.append(time.perf_counter_ns() - t0)
    us = np.asarray(times, dtype=np.float64) / 1000.0
    return {"poses": int(us.size), "p50_us": float(np.percentile(us, 50)), "p99_us": float(np.percentile(us, 99)),
            "mean_us": float(us.mean()), "includes": "pose_features + ONNX run, batch 1, CPU", "network": True}


def stage_infer_cost(ctx: Context) -> Dict[str, Any]:
    _require_declared("infer_cost")
    try:
        import onnxruntime  # noqa: F401
    except ImportError as exc:
        raise Incomplete(f"BLOCKED: infer_cost: {exc}")
    arrs = dict(np.load(ctx.out["arrays"]))
    test = arrs["idx_test"]
    onnx_lat = CB.measure_onnx_latency(Path(ctx.out["onnx"]), arrs["features"][test], int(ctx.p["warmup"]))
    table_lat = BL.measure_table_latency(arrs, test, int(ctx.p["warmup"]))
    e2e = _end_to_end_latency(Path(ctx.out["onnx"]), arrs, test, float(ctx.out["median_distance"]),
                              int(ctx.p["warmup"]))
    out = {"model_onnx_batch1": onnx_lat, "network_with_features_batch1": e2e, "pose_table_numpy": table_lat,
           "note": "Per-pose CPU time only. Not converted into tile keys and not gated."}
    ctx.metrics["network_with_features_p50_us"] = round(e2e["p50_us"], 3)
    (ctx.stage_dir / "infer_cost.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    ctx.metrics["onnx_p50_us"] = round(onnx_lat["p50_us"], 3)
    ctx.metrics["onnx_p99_us"] = round(onnx_lat["p99_us"], 3)
    ctx.metrics["table_p50_us"] = round(table_lat["p50_us"], 3)
    return out


# -- 07 eval (C++ evaluator) -------------------------------------------------------------------

def stage_eval(ctx: Context) -> Dict[str, Any]:
    exe = fc.BIN / DATAGEN
    budget = _limit("eval")
    t0 = time.time()
    csvs = {"model": ctx.out["model_csv"], **{k: v for k, v in ctx.out["baseline_csv"].items()}}
    outs: Dict[str, str] = {}
    for run in EVAL_RUNS:
        remaining = budget - (time.time() - t0)
        out_dir = ctx.stage_dir / run
        args: List[Any] = [exe, "--eval", "--dataset", ctx.out["dataset"], "--predictions", csvs[run],
                           "--out", out_dir]
        args += ["--smoke"] if ctx.mode == "quick" else ["--splats", ctx.p["splats"], "--res", ctx.p["res"]]
        proc = TO.run_timed(args, timeout_s=remaining, log=ctx.stage_dir / f"eval_{run}.log",
                            ok_codes=(0, 2, 5, 6))
        if proc.returncode == 2:
            raise Incomplete(f"{DATAGEN} exit 2: an input asset is missing (see eval_{run}.log)")
        if proc.returncode == 5:
            raise fc.StepFailed(f"{DATAGEN} exit 5: tile-key buffer overflow (see eval_{run}.log)")
        if proc.returncode == 6:
            raise fc.StepFailed(f"{DATAGEN} exit 6: a degenerate or unscored view (see eval_{run}.log)")
        eval_csv = out_dir / "eval.csv"
        if not eval_csv.is_file():
            raise fc.StepFailed(f"{DATAGEN} --eval wrote no eval.csv for {run}")
        outs[run] = str(eval_csv)
    TO.check_elapsed("eval", t0, budget)
    return {"eval": outs}


# -- 08 summary (the deciding stage) -----------------------------------------------------------

def stage_summary(ctx: Context) -> Dict[str, Any]:
    split = json.loads(Path(ctx.out["split_file"]).read_text(encoding="utf-8"))
    ids = sorted(int(v) for v in split["view_ids"]["test"])
    cap_ids = set(int(v) for v in split["cap_test_view_ids"])
    tabs = {run: _read_eval(Path(ctx.out["eval"][run])) for run in EVAL_RUNS}
    for run, tab in tabs.items():
        for method in ("b0_frustum", "oracle_scalar", "pred_scalar"):
            if len(tab.get(method, {})) != len(ids):
                raise fc.StepFailed(f"eval of {run} holds {len(tab.get(method, {}))} rows for {method}, "
                                    f"expected {len(ids)}")
    mtab = tabs["model"]
    b0 = _col(mtab, "b0_frustum", ids)
    orc = _col(mtab, "oracle_scalar", ids)
    kb0 = sum(b0)
    base_keys = {run: sum(_col(tabs[run], "pred_scalar", ids)) for run in EVAL_RUNS[1:]}
    gated: List[Dict[str, object]] = []
    for name, method in (("model_scalar", "pred_scalar"), ("model_grid", "pred_grid")):
        arm = _col(mtab, method, ids)
        gated.append(GM.arm_row(name, _psnr(mtab, method, ids), sum(arm), kb0, base_keys["base_const"],
                                base_keys["base_teleport"], base_keys["base_table"],
                                GM.eta_mean(b0, orc, arm)))
    reported: List[Dict[str, object]] = []
    for run in EVAL_RUNS[1:]:
        arm = _col(tabs[run], "pred_scalar", ids)
        reported.append(GM.arm_row(run, _psnr(tabs[run], "pred_scalar", ids), sum(arm), kb0,
                                   base_keys["base_const"], base_keys["base_teleport"], base_keys["base_table"],
                                   GM.eta_mean(b0, orc, arm)))
    result = GM.evaluate_gate(gated)
    for row in gated + reported:
        ctx.metrics[f"{row['unit']}_frac_views_40db"] = float(row["frac_views_at_40db"])
        ctx.metrics[f"{row['unit']}_key_reduction_vs_b0"] = float(row["key_reduction_vs_b0"])
    cap_note = []
    for row_name, tab, method in (("model_scalar", mtab, "pred_scalar"), ("model_grid", mtab, "pred_grid")):
        cids = [v for v in ids if v in cap_ids]
        if cids:
            cap_note.append(f"{row_name}: {GM.frac_at(_psnr(tab, method, cids)):.4f} of the {len(cids)} "
                            "polar-cap test views at 40 dB or more")
    notes = [f"Test views: {len(ids)}; polar cap test views: {len(cap_ids)}. Teleport partner and table use the "
             "same margin procedure as the model.",
             f"Margins: {json.dumps(ctx.out['margins'])}. Calibration level {ctx.p['level']}.",
             f"Chosen fit: {ctx.out['chosen']['file']} ({ctx.out['rule']}).",
             f"ONNX parity max abs error {ctx.out['parity_max_abs_err']:.2e}.",
             "Pose-table, ONNX per-pose CPU times: see 06_infer_cost/infer_cost.json (not gated)."] + cap_note
    report = ctx.root / "reports" / "summary.md"
    RP.write(report, RP.render(ctx.mode, f"{result.verdict}. {result.detail}", gated, reported, notes))
    return {**ctx.decide_gate(result, report="reports/summary.md",
                              note=f"chosen {ctx.out['chosen']['file']}"),
            "gated_arms": gated, "reported_arms": reported}


def _params() -> Params:
    common = dict(taus=FLOW["tau_list"], seeds=FLOW["train_seeds"], hidden=FLOW["hidden"],
                  lr=FLOW["learning_rate"], level=FLOW["calibration_level"],
                  res=FLOW["res"], splats=FLOW["splat_count"],
                  split_seed=FLOW["split_seed"], cap_half_angle_deg=FLOW["cap_half_angle_deg"],
                  warmup=FLOW["infer"]["warmup"])
    full = dict(epochs=FLOW["full_epochs"], patience=FLOW["patience"], split_groups=FLOW["full_split_groups"])
    quick = dict(epochs=FLOW["quick_epochs"], patience=2, split_groups=None)
    return Params(full=full, quick=quick, common=common)


STAGES = [
    Stage("dataset_check", limited("dataset_check", stage_dataset_check),
          "33 splat dataset: sha256 against its sidecar and the pin; read only"),
    Stage("features_split", limited("features_split", stage_features_split),
          "pole-safe features; direction-grouped train / selection / calibration / test"),
    Stage("baselines", limited("baselines", stage_baselines),
          "base_const, base_teleport, base_table; margins on calibration; CSVs"),
    Stage("train", limited("train", stage_train), "pinball fits on the GPU (CUDA only); selection on the CPU"),
    Stage("calibrate_export", limited("calibrate_export", stage_calibrate_export),
          "margins, deployed ONNX, parity, test predictions (CPU, batch 1)"),
    Stage("infer_cost", limited("infer_cost", stage_infer_cost),
          "single-pose CPU latency of the ONNX and the pose table; reported only"),
    Stage("eval", limited("eval", stage_eval), "4 evaluator runs (--eval) on the test views"),
    Stage("summary", limited("summary", stage_summary), "gate A decision and reports/summary.md"),
]

PIPE = Pipeline(IDEA, gate=GATE_TEXT, gate_spec={"A": GM.GATE_SPEC}, params=_params(), stages=STAGES)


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
    if not introspect and not (fc.BIN / DATAGEN).is_file():
        print(f"[playground] build not found: {fc.BIN / DATAGEN}", flush=True)
        print("[playground] build first:  cmake --build build --config Release --target nosp_splat_datagen", flush=True)
        return 2
    if full:
        print(FULL_WARNING, flush=True)
        for name, rec in FLOW["stages"].items():
            print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                  f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
