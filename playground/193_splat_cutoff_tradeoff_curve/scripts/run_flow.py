"""Idea 193 -- splat cutoff trade-off curve (a measurement; reads idea 185's output; nothing is trained).

  run_all.bat --quick     two margins, the scalar head and the pose table, on idea 33's quick dataset: wiring only
  run_all.bat --full      every arm at every margin on idea 33's full dataset (about 25 min; --full is required)
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_source ... 05_summary):

  source        idea 185's files and modules present and pinned; 185's checkpoint name; 185's record sums; test views
  predictions   raw cutoffs (185's raw graph, ONNX on the CPU, batch 1, 185's own _run_rows) plus each margin,
                clipped to 1; one CSV per arm and margin in 185's header; checked against 185's stored predictions
  eval          nosp_splat_datagen --eval on each CSV, on the test views; each run killed at its limit
  breakdown     measured time per view by part (feature build, network on CPU and GPU, pose table, fast features);
                reported only, never decides the verdict
  summary       validity gate (GateSpec, one row per evaluator run), curve.csv, matched-quality read, summary.md

The verdict is validity only. The curve goes into the report and the key metrics, never into the verdict word.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

sys.dont_write_bytecode = True  # no __pycache__ in idea 185's folders or here

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402  (_shared, read only)
import curve_core as CC  # noqa: E402  (this idea's pure helpers)
import fast_features as FF  # noqa: E402  (this idea's one-pose feature build; same 30 columns as 185)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "curve.json").read_text(encoding="utf-8"))
DATAGEN = "nosp_splat_datagen.exe"
GRID_CELLS = 64
PRED_TOL = 1e-6  # 185 writes predictions with 9 significant digits
TEST_VIEWS = int(CFG["test_views"])
TIMING_PASSES = int(CFG["timing_passes"])
NET_ARMS = ("network_scalar", "network_grid")
REF_ARM = "pose_table"
DECLARED = "MEASUREMENT ONLY. PASS means the curve is valid, never that a method wins."
GATE = (
    "Idea 193 validity gate (measurement only). Validity: for every evaluator run (one per arm and margin), the pins "
    "match, the run finished with every test view scored (309 on the full run), and its no-cutoff (b0_frustum) and "
    "oracle key sums equal idea 185's record. The curve (removal, shares at 40, 35 and 30 dB, worst and mean PSNR) and "
    "the matched-quality read are reported in the detail and the key metrics and never decide the verdict."
)
GATE_SPEC = GateSpec(
    quantifier="every", unit="evaluator run",
    criteria=(Criterion("pins_match", "==", 1), Criterion("finished_all_views", "==", 1),
              Criterion("b0_equal_185", "==", 1), Criterion("oracle_equal_185", "==", 1)),
    quantifier_phrase="for every evaluator run",
    min_units=1,
    model_scored=False,
    baseline="idea 185's recorded no-cutoff (b0_frustum) and oracle key sums; no method is compared here",
    notes="validity of the measurement only; the curve is reported, never gated",
)


def limit(stage: str) -> float:
    return float(CFG["stages"][stage]["timeout_seconds"])


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout. Past the limit the stage is a step failure."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # handed back to the caller unchanged
            box["exc"] = exc

    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise fc.StepFailed(f"stage {name} passed its {timeout_s:.0f} s timeout")
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        return with_timeout(name, lambda: body(ctx), limit(name))
    return Stage(name, fn, doc)


# -- paths, pins, modules -----------------------------------------------------------------------------

def source_dir(mode: str) -> Path:
    return REPO / CFG["source_dirs"][mode]


def ckpt_path(mode: str) -> Path:
    """185's chosen fit for this mode (full and quick choose different fits)."""
    return source_dir(mode) / CFG["checkpoint_by_mode"][mode]


def _base(path_text: str) -> str:
    return str(path_text).replace("\\", "/").split("/")[-1]


def pin_targets(mode: str) -> Dict[str, Path]:
    src = source_dir(mode)
    out: Dict[str, Path] = {k: src / rel for k, rel in CFG["source_files"].items()}
    out["checkpoint"] = ckpt_path(mode)
    out.update({f"module_{k}": REPO / rel for k, rel in CFG["source_modules"].items()})
    out["dataset"] = REPO / CFG["dataset"][mode]
    return out


def pin_problems(pins: Dict[str, str], targets: Dict[str, Path]) -> Tuple[List[str], List[str]]:
    """(unpinned, bad): an empty pin is unpinned (INCOMPLETE); a missing or changed file is bad (ERROR)."""
    unpinned: List[str] = []
    bad: List[str] = []
    for key, path in targets.items():
        want = str(pins.get(key, "")).strip()
        if not want:
            unpinned.append(f"{key} is not pinned")
        elif not path.is_file():
            bad.append(f"{key} is missing ({path.name})")
        else:
            got = fc.sha256_file(path)
            if got != want:
                bad.append(f"{key} is {got}, pinned {want}")
    return unpinned, bad


def load_by_path(name: str, path: Path):
    """A module loaded by path under a private name. Read only: the file is never edited or copied."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise fc.StepFailed(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_185() -> Tuple[Any, Any]:
    """Idea 185's calibrate and baselines by path. baselines.py does `from calibrate import ...`, so the plain
    name must point at the module loaded here, in this process only; anything else is refused."""
    cal = load_by_path("idea185_calibrate_for_193", REPO / CFG["source_modules"]["calibrate"])
    sys.modules.setdefault("calibrate", cal)
    if sys.modules["calibrate"] is not cal:
        raise fc.StepFailed("a different module already holds the name 'calibrate'; baselines.py would load it")
    bl = load_by_path("idea185_baselines_for_193", REPO / CFG["source_modules"]["baselines"])
    return cal, bl


# -- small readers ------------------------------------------------------------------------------------

def read_eval_rows(path: Path) -> Dict[str, Dict[int, Dict[str, str]]]:
    table: Dict[str, Dict[int, Dict[str, str]]] = {}
    with path.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            table.setdefault(r["method"], {})[int(r["view_id"])] = r
    return table


def keys_sum(table: Dict[str, Dict[int, Dict[str, str]]], method: str, ids: List[int]) -> Optional[float]:
    rows = table.get(method, {})
    if any(v not in rows for v in ids):
        return None
    return float(sum(int(round(float(rows[v]["tile_keys"]))) for v in ids))


def _same(a: Optional[float], b: Optional[float]) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) < 0.5


def _ok_psnr(row: Dict[str, str]) -> bool:
    try:
        return math.isfinite(float(row["psnr"])) and math.isfinite(float(row["tile_keys"]))
    except (KeyError, TypeError, ValueError):
        return False


def read_pred_csv(path: Path) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray]]:
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    view = np.array([int(r["view_id"]) for r in rows], dtype=np.int64)
    s = np.array([float(r["t_scalar_pred"]) for r in rows], dtype=np.float64)
    g = None
    if rows and "t_grid_pred_00" in rows[0]:
        g = np.array([[float(r[f"t_grid_pred_{i:02d}"]) for i in range(GRID_CELLS)] for r in rows],
                     dtype=np.float64)
    return view, s, g


# -- 01 source ----------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    mode = ctx.mode
    targets = pin_targets(mode)
    missing = [f"{k} ({p})" for k, p in targets.items() if not p.is_file()]
    if missing:
        hint = ("quick needs idea 185's quick output and idea 33's quick dataset (run 185 --quick first)"
                if mode == "quick" else "full needs idea 185's full output and idea 33's full dataset")
        raise Incomplete(f"not set up: {len(missing)} input(s) missing, for example {missing[0]}; {hint}")
    binary = fc.BIN / DATAGEN
    if not binary.is_file():
        raise Incomplete(f"build first: {binary} is missing (cmake --build build --config Release --target "
                         "nosp_splat_datagen)")
    unpinned, bad = pin_problems(CFG["pins"][mode], targets)
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned))

    src = source_dir(mode)
    f = {k: src / rel for k, rel in CFG["source_files"].items()}
    with np.load(f["arrays"]) as z:
        arrs = {k: np.array(z[k]) for k in z.files}
    test = np.asarray(arrs["idx_test"], dtype=np.int64)
    view = np.asarray(arrs["view_id"], dtype=np.int64)
    test_ids = [int(v) for v in view[test]]
    if len(set(test_ids)) != len(test_ids):
        raise fc.StepFailed("duplicate test view ids in 185's arrays")
    if mode == "full" and len(test_ids) != TEST_VIEWS:
        raise fc.StepFailed(f"the full run has {len(test_ids)} test views, expected {TEST_VIEWS}")
    split = json.loads(f["split"].read_text(encoding="utf-8"))
    if sorted(int(v) for v in split["view_ids"]["test"]) != sorted(test_ids):
        raise fc.StepFailed("185's split.json test ids differ from its arrays.npz")
    cal_json = json.loads(f["calibrate"].read_text(encoding="utf-8"))
    level = float(CFG["calibration_level"])
    if abs(float(cal_json["level"]) - level) > 1e-12:
        raise fc.StepFailed(f"185 calibrated at {cal_json['level']}, this idea reads {level}")
    want_ckpt = CFG["checkpoint_by_mode"][mode]
    if _base(cal_json["checkpoint"]) != _base(want_ckpt):
        raise fc.StepFailed(f"185's calibrate.json names checkpoint {_base(cal_json['checkpoint'])}; this {mode} "
                            f"run is configured for {_base(want_ckpt)}")

    rec = read_eval_rows(f["record_eval"])
    record = {"b0_keys": keys_sum(rec, "b0_frustum", test_ids),
              "oracle_keys": keys_sum(rec, "oracle_scalar", test_ids)}
    if record["b0_keys"] is None or record["oracle_keys"] is None:
        raise fc.StepFailed("185's eval record lacks rows for the test views")

    cal_mod, bl_mod = load_185()
    arms = bl_mod.build_arms(arrs, level)
    own = {
        "network_scalar": float(cal_json["margins"]["model_scalar"]),
        "network_grid": float(cal_json["margins"]["model_grid"]),
        "pose_table": float(arms["base_table"]["margin"]),
        "constant": float(arms["base_const"]["margin"]),
    }
    print(f"  {len(test_ids)} test views; checkpoint {_base(want_ckpt)}; 185 record: b0 {record['b0_keys']:.0f}, "
          f"oracle {record['oracle_keys']:.0f}", flush=True)
    return {"dataset": str(REPO / CFG["dataset"][mode]), "test_ids": test_ids, "record": record,
            "own_margins": own, "pins_match": True, "checkpoint": str(ckpt_path(mode)),
            "arrays": str(f["arrays"]), "raw_graph": str(f["raw_graph"]), "deployed_csv": str(f["deployed_csv"]),
            "base_const_csv": str(f["base_const_csv"]), "base_table_csv": str(f["base_table_csv"])}


# -- 02 predictions -----------------------------------------------------------------------------------

def body_predictions(ctx: Context) -> Dict[str, Any]:
    src = ctx.out
    cal_mod, bl_mod = load_185()
    level = float(CFG["calibration_level"])
    with np.load(src["arrays"]) as z:
        arrs = {k: np.array(z[k]) for k in z.files}
    test = np.asarray(arrs["idx_test"], dtype=np.int64)
    view = np.asarray(arrs["view_id"], dtype=np.int64)[test]
    feats = np.asarray(arrs["features"], dtype=np.float32)[test]
    own = src["own_margins"]

    # Pre-margin raw values: 185's raw graph (sigmoid heads, zero margins), run on the test features.
    raw_s, raw_g = cal_mod._run_rows(Path(src["raw_graph"]), feats)

    # Check 1: raw + 185's margin reproduces 185's stored deployed predictions (pre-margin provenance).
    dep_view, dep_s, dep_g = read_pred_csv(Path(src["deployed_csv"]))
    if not np.array_equal(dep_view, view) or dep_g is None:
        raise fc.StepFailed("185's pred_model.csv does not match the test views or lacks the grid columns")
    d_s = float(np.max(np.abs(CC.clip_unit(raw_s, own["network_scalar"]) - dep_s)))
    d_g = float(np.max(np.abs(CC.clip_unit(raw_g, own["network_grid"]) - dep_g)))
    if max(d_s, d_g) > PRED_TOL:
        raise fc.StepFailed(f"raw graph plus 185's margin does not reproduce 185's predictions "
                            f"(max {max(d_s, d_g):.3g})")

    # Check 2: the baselines' raw values plus their margins reproduce 185's stored baseline predictions.
    arms = bl_mod.build_arms(arrs, level)
    checks = {"network_scalar": d_s, "network_grid": d_g}
    for base, key, path_key in (("base_table", "pose_table", "base_table_csv"),
                                ("base_const", "constant", "base_const_csv")):
        bview, bs, _ = read_pred_csv(Path(src[path_key]))
        if not np.array_equal(bview, view):
            raise fc.StepFailed(f"185's {path_key} does not match the test views")
        checks[key] = float(np.max(np.abs(CC.clip_unit(arms[base]["raw_test"], arms[base]["margin"]) - bs)))
        if checks[key] > PRED_TOL:
            raise fc.StepFailed(f"{key}: raw plus margin does not reproduce 185's stored predictions "
                                f"(max {checks[key]:.3g})")
    raw_table = np.asarray(arms["base_table"]["raw_test"], dtype=np.float64)
    raw_const = np.asarray(arms["base_const"]["raw_test"], dtype=np.float64)

    # One spec per arm. The grid arm writes both columns: its scalar column is the scalar head at the same margin
    # and is not read; only pred_grid is scored for that arm.
    specs = [
        {"arm": "network_scalar", "col": raw_s, "grid": None, "own": own["network_scalar"]},
        {"arm": "network_grid", "col": raw_s, "grid": raw_g, "own": own["network_grid"]},
        {"arm": "pose_table", "col": raw_table, "grid": None, "own": own["pose_table"]},
        {"arm": "constant", "col": raw_const, "grid": None, "own": own["constant"]},
    ]
    arm_names = list(ctx.p["arms"])
    include_own = bool(ctx.p["include_own"])
    margins = list(ctx.p["margins"])
    runs: List[Dict[str, Any]] = []
    for spec in specs:
        if spec["arm"] not in arm_names:
            continue
        for k, (margin, label) in enumerate(CC.margins_for_arm(margins, spec["own"], include_own)):
            name = f"{spec['arm']}_m{k:02d}"
            path = ctx.stage_dir / f"pred_{name}.csv"
            t_s = CC.clip_unit(spec["col"], margin)
            t_g = CC.clip_unit(spec["grid"], margin) if spec["grid"] is not None else None
            cal_mod.write_predictions_csv(path, view, t_s, t_g)
            runs.append({"name": name, "arm": spec["arm"], "margin": float(margin), "label": label,
                         "csv": str(path), "method": "pred_grid" if spec["grid"] is not None else "pred_scalar"})
    print(f"  {len(runs)} predictions files written; pre-margin checks (max abs diff): "
          + ", ".join(f"{k} {v:.2e}" for k, v in checks.items()), flush=True)
    return {"runs": runs, "pred_check": checks}


# -- 03 eval (C++ evaluator, one process per run) -----------------------------------------------------

def run_once(args: List[Any], timeout_s: float, log: Path) -> Optional[int]:
    """One evaluator run with a hard limit (the pattern of idea 185's timeouts.py). Returns the exit code,
    or None when the run was killed at its limit."""
    fc._record_binary(str(args[0]))
    log.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run([str(a) for a in args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=float(timeout_s))
    except subprocess.TimeoutExpired:
        log.write_text(f"killed after {float(timeout_s):.0f} s\n", encoding="utf-8")
        return None
    except OSError as exc:
        raise fc.StepFailed(f"cannot launch {args[0]}: {exc}") from exc
    log.write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    return int(proc.returncode)


def score_run(run: Dict[str, Any], eval_csv: Path, rc: Optional[int], test_ids: List[int]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"name": run["name"], "arm": run["arm"], "margin": float(run["margin"]),
                           "label": run["label"], "method": run["method"], "exit_code": rc,
                           "eval_csv": str(eval_csv), "scored_views": 0, "b0_keys": None,
                           "oracle_keys": None, "arm_keys": None, "psnr": []}
    if rc != 0 or not eval_csv.is_file():
        return out
    table = read_eval_rows(eval_csv)
    used = table.get(run["method"], {})
    scored = [v for v in test_ids if v in used and _ok_psnr(used[v])]
    out["scored_views"] = len(scored)
    if len(scored) == len(test_ids):
        out["psnr"] = [float(used[v]["psnr"]) for v in test_ids]
    out["b0_keys"] = keys_sum(table, "b0_frustum", test_ids)
    out["oracle_keys"] = keys_sum(table, "oracle_scalar", test_ids)
    out["arm_keys"] = keys_sum(table, run["method"], test_ids)
    return out


def body_eval(ctx: Context) -> Dict[str, Any]:
    exe = fc.BIN / DATAGEN
    test_ids = [int(v) for v in ctx.out["test_ids"]]
    n_expected = TEST_VIEWS if ctx.mode == "full" else len(test_ids)
    budget = limit("eval") - 60.0  # the stage limit minus a margin for the summary's own file work
    per_run = float(CFG["eval_run_timeout_s"])
    extra: List[Any] = ["--smoke"] if ctx.mode == "quick" else ["--splats", str(ctx.p["splats"]),
                                                              "--res", str(ctx.p["res"])]
    t0 = time.time()
    results: List[Dict[str, Any]] = []
    for run in ctx.out["runs"]:
        out_dir = ctx.stage_dir / "runs" / run["name"]
        args: List[Any] = [exe, "--eval", "--dataset", ctx.out["dataset"], "--predictions", run["csv"],
                           "--out", out_dir] + extra
        remaining = budget - (time.time() - t0)
        rc = None
        wall = 0.0
        if remaining > 0:
            t_run = time.time()
            rc = run_once(args, min(per_run, remaining), ctx.stage_dir / "logs" / f"{run['name']}.log")
            wall = time.time() - t_run
        if rc == 2:  # an input asset is missing: not a result, as in idea 185
            raise Incomplete(f"{DATAGEN} exit 2: an input asset is missing (see logs/{run['name']}.log)")
        results.append({**score_run(run, out_dir / "eval.csv", rc, test_ids), "wall_s": wall})
        print(f"  {run['name']}: exit {rc}", flush=True)
    return {"results": results, "n_expected": n_expected}


# -- 04 breakdown (measured time per view by part; reported, never decides) ----------------------------

def time_us(fn: Callable[[int], Any], items: Sequence[int], warmup: int) -> List[float]:
    """Per-item wall time in microseconds. The first `warmup` items are a warm-up and not timed. The whole list is
    then timed TIMING_PASSES times; each item keeps the median over the passes."""
    seq = [int(i) for i in items]
    for i in seq[:max(0, int(warmup))]:
        fn(i)
    passes: List[List[float]] = []
    for _ in range(TIMING_PASSES):
        row: List[float] = []
        for i in seq:
            t0 = time.perf_counter_ns()
            fn(i)
            row.append((time.perf_counter_ns() - t0) / 1000.0)
        passes.append(row)
    return [float(v) for v in np.median(np.asarray(passes, dtype=np.float64), axis=0)]


def pct_stats(us: Sequence[float]) -> Dict[str, Any]:
    a = np.asarray(us, dtype=np.float64)
    return {"poses": int(a.size), "passes": TIMING_PASSES, "p50_us": float(np.percentile(a, 50)),
            "p95_us": float(np.percentile(a, 95)), "mean_us": float(a.mean())}


def batched_stats(whole: Callable[[], float], n: int, reps: int = 5) -> Dict[str, Any]:
    """One forward of all n views per call, timed `reps` times after one warm-up call; per view in microseconds."""
    whole()
    per = np.asarray([whole() for _ in range(reps)], dtype=np.float64) / float(n)
    return {"views": int(n), "reps": int(reps), "per_view_p50_us": float(np.median(per)),
            "per_view_min_us": float(per.min())}


def gpu_ort(onnx_path: Path, feats: np.ndarray, warmup: int) -> Optional[Dict[str, Any]]:
    """185's ONNX on ONNX Runtime's CUDA provider. None when this environment has no CUDA provider."""
    import onnxruntime as ort  # lazy: inference only

    if "CUDAExecutionProvider" not in ort.get_available_providers():
        return None
    sess = ort.InferenceSession(str(onnx_path), providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    if "CUDAExecutionProvider" not in sess.get_providers():
        return None

    def one(k: int) -> None:
        sess.run(["t_scalar", "t_grid"], {"features": feats[k:k + 1]})

    def whole() -> float:
        t0 = time.perf_counter_ns()
        sess.run(["t_scalar", "t_grid"], {"features": feats})
        return (time.perf_counter_ns() - t0) / 1000.0

    return {"method": "onnxruntime CUDAExecutionProvider (transfers inside the session run)",
            "batch1": pct_stats(time_us(one, range(feats.shape[0]), warmup)),
            "batched": batched_stats(whole, int(feats.shape[0]))}


def gpu_torch(cal: Any, ckpt: Path, hidden: List[int], feats: np.ndarray, warmup: int) -> Dict[str, Any]:
    """185's stored torch weights on cuda. Inference only; torch is imported here, lazily."""
    try:
        import torch  # lazy: inference only, this stage alone
    except ImportError:
        return {"status": "GPU not available: torch is not importable here"}
    if not torch.cuda.is_available():
        return {"status": "GPU not available: CUDA is not visible to torch"}
    net = cal._load_net(ckpt, int(feats.shape[1]), hidden).to("cuda")
    X = torch.from_numpy(np.ascontiguousarray(feats))

    def one(k: int) -> None:
        torch.cuda.synchronize()
        x = torch.from_numpy(np.ascontiguousarray(feats[k:k + 1])).to("cuda")
        with torch.no_grad():
            y = net(x)
            _s = torch.sigmoid(y[:, :1]).cpu()
            _g = torch.sigmoid(y[:, 1:]).cpu()
        torch.cuda.synchronize()

    def whole() -> float:
        torch.cuda.synchronize()
        t0 = time.perf_counter_ns()
        x = X.to("cuda")
        with torch.no_grad():
            y = net(x)
            _s = torch.sigmoid(y[:, :1]).cpu()
            _g = torch.sigmoid(y[:, 1:]).cpu()
        torch.cuda.synchronize()
        return (time.perf_counter_ns() - t0) / 1000.0

    return {"method": f"torch {torch.__version__} on cuda, 185's stored weights {ckpt.name} (inference only)",
            "batch1": pct_stats(time_us(one, range(feats.shape[0]), warmup)),
            "batched": batched_stats(whole, int(feats.shape[0]))}


def gpu_section(cal: Any, onnx_path: Path, ckpt: Path, feats: np.ndarray, warmup: int) -> Dict[str, Any]:
    try:
        res = gpu_ort(onnx_path, feats, warmup)
    except Exception:  # a broken CUDA provider is recorded as no GPU path, then torch is tried
        res = None
    if res is None:
        res = gpu_torch(cal, ckpt, list(CFG["hidden"]), feats, warmup)
    return res


def _mm(vals: List[float]) -> Dict[str, Optional[float]]:
    return {"runs": len(vals), "min": min(vals) if vals else None, "max": max(vals) if vals else None,
            "mean": (sum(vals) / len(vals)) if vals else None}


def body_breakdown(ctx: Context) -> Dict[str, Any]:
    src = ctx.out
    cal_mod, bl_mod = load_185()
    fe = load_by_path("idea185_features_for_193", REPO / CFG["source_modules"]["features"])
    warm = int(ctx.p["warmup"])
    files = {k: source_dir(ctx.mode) / rel for k, rel in CFG["source_files"].items()}
    median = float(json.loads(files["split"].read_text(encoding="utf-8"))["median_distance"])
    with np.load(files["arrays"]) as z:
        arrs = {k: np.array(z[k]) for k in z.files}
    test = np.asarray(arrs["idx_test"], dtype=np.int64)
    n = int(test.size)
    ids = list(range(n))
    pos, tgt, up = arrs["pos"], arrs["tgt"], arrs["up"]
    feats = np.asarray(arrs["features"], dtype=np.float32)[test]

    # 185's feature build, one pose at a time: slicing, the call, float32 output (the same work in both rows below).
    def feature_one(k: int) -> None:
        i = int(test[k])
        fe.pose_features(pos[i:i + 1], tgt[i:i + 1], up[i:i + 1], median)

    feat = pct_stats(time_us(feature_one, ids, warm))

    # The fast one-pose feature build: equal to 185's pose_features on all test views, or not reported.
    ref = fe.pose_features(pos[test], tgt[test], up[test], median)
    rows_pos, rows_tgt, rows_up = pos[test].tolist(), tgt[test].tolist(), up[test].tolist()
    fast_all = np.asarray([FF.pose_features_one(rows_pos[k], rows_tgt[k], rows_up[k], median) for k in ids],
                          dtype=np.float64)
    fast_diff = float(np.max(np.abs(fast_all - ref.astype(np.float64))))
    if fast_diff <= 1e-6:
        def fast_one(k: int) -> None:  # comparable with feature_one: same indexing, conversion and float32 output
            i = int(test[k])
            np.asarray(FF.pose_features_one(pos[i].tolist(), tgt[i].tolist(), up[i].tolist(), median),
                       dtype=np.float32)[None, :]

        fast: Any = pct_stats(time_us(fast_one, ids, warm))

        def fast_compute_one(k: int) -> None:  # compute only: the inputs are already Python lists
            FF.pose_features_one(rows_pos[k], rows_tgt[k], rows_up[k], median)

        fast_compute: Any = pct_stats(time_us(fast_compute_one, ids, warm))
    else:
        fast = f"fast features differ: not reported (max abs diff {fast_diff:.3g})"
        fast_compute = fast

    import onnxruntime as ort  # lazy: inference only
    sess = ort.InferenceSession(str(files["deployed_onnx"]), providers=["CPUExecutionProvider"])

    def onnx_one(k: int) -> None:
        sess.run(["t_scalar", "t_grid"], {"features": feats[k:k + 1]})

    onnx_cpu = pct_stats(time_us(onnx_one, ids, warm))

    t = np.asarray(arrs["t_scalar"], dtype=np.float64)
    shell = np.asarray(arrs["shell_code"])
    unit = np.asarray(arrs["unit_dir"], dtype=np.float64)
    tr = np.asarray(arrs["idx_train"], dtype=np.int64)

    def table_one(k: int) -> None:
        bl_mod.table_pred(t, unit, shell, tr, np.array([int(test[k])]))

    table = pct_stats(time_us(table_one, ids, warm))
    gpu = gpu_section(cal_mod, files["deployed_onnx"], ckpt_path(ctx.mode), feats, warm)
    gpu_b1 = gpu.get("batch1")
    gpu_mean = gpu_b1["mean_us"] if isinstance(gpu_b1, dict) else None

    fast_mean = fast["mean_us"] if isinstance(fast, dict) else None
    learned_cpu = CC.shares({"feature_build_cpu": feat["mean_us"], "network_onnx_cpu_batch1": onnx_cpu["mean_us"]})
    learned_cpu_fast = CC.shares({"feature_build_fast_cpu": fast_mean, "network_onnx_cpu_batch1": onnx_cpu["mean_us"]})
    fast_ratio = (feat["mean_us"] / fast_mean) if fast_mean else None
    learned_gpu = CC.shares({"feature_build_cpu": feat["mean_us"], "network_gpu_batch1": gpu_mean})
    table_share = CC.shares({"pose_table_lookup_cpu": table["mean_us"]})

    n_expected = int(src["n_expected"])
    rough = [float(r["wall_s"]) * 1e6 / n_expected for r in src["results"]
             if r.get("exit_code") == 0 and float(r.get("wall_s", 0.0)) > 0.0]
    splat = {
        "measured": False,
        "statement": ("the evaluator counts sort keys and does not time the splat pass; the time saved by a cutoff "
                      "is therefore not measured here"),
        "rough_wall_us_per_view": _mm(rough),
        "rough_note": ("ROUGH upper figure: wall time of one evaluator run divided by its views. Each run renders "
                       "every method in its CSV, loads the mesh and computes PSNR, so it is not per arm and not "
                       "sort or raster time alone."),
    }
    validity = {
        "feature_build_cpu": "measured",
        "network_onnx_cpu_batch1": "measured",
        "network_gpu": ("measured" if isinstance(gpu_b1, dict)
                        else f"not measurable: {gpu.get('status', 'no GPU path')}"),
        "pose_table_lookup_cpu": "measured",
        "feature_build_fast_cpu": "measured" if isinstance(fast, dict) else fast,
        "splat_pass_sort_and_raster": "not measurable here: the evaluator writes no time column (rough figure only)",
    }
    bd = {"views": n, "warmup": warm, "timing_passes": TIMING_PASSES,
          "parts_us": {"feature_build_cpu": feat, "feature_build_fast_cpu": fast,
                       "feature_build_fast_compute_only_cpu": fast_compute,
                       "network_onnx_cpu_batch1": onnx_cpu, "network_gpu": gpu, "pose_table_lookup_cpu": table},
          "fast_features_max_abs_diff_to_185": fast_diff, "fast_features_speed_ratio_185_over_fast": fast_ratio,
          "shares_learned_cpu_percent": learned_cpu, "shares_learned_cpu_fast_features_percent": learned_cpu_fast,
          "shares_learned_gpu_batch1_percent": learned_gpu,
          "shares_table_percent": table_share, "splat_pass": splat, "validity": validity}
    for k, s in (("feature_build", feat), ("network_onnx_cpu", onnx_cpu), ("pose_table", table)):
        ctx.metrics[f"breakdown_{k}_mean_us"] = float(s["mean_us"])
    if gpu_mean is not None:
        ctx.metrics["breakdown_network_gpu_batch1_mean_us"] = float(gpu_mean)
    reports = ctx.root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "breakdown.json").write_text(json.dumps(bd, indent=2, default=float), encoding="utf-8")
    gpu_name = gpu.get("method", gpu.get("status", ""))
    print(f"  per-view means (us): feature {feat['mean_us']:.1f}, ONNX CPU {onnx_cpu['mean_us']:.1f}, "
          f"table {table['mean_us']:.1f}, GPU batch 1 {'n/a' if gpu_mean is None else f'{gpu_mean:.1f}'} "
          f"({gpu_name})", flush=True)
    return {"breakdown": bd}


def render_breakdown(bd: Dict[str, Any]) -> List[str]:
    p = bd["parts_us"]
    sc = bd["shares_learned_cpu_percent"]
    sg = bd["shares_learned_gpu_batch1_percent"]
    gpu = p["network_gpu"]
    gpu_b1 = gpu.get("batch1")

    def cells(s: Any) -> str:
        if not isinstance(s, dict):
            return "- | - | -"
        return f"{s['p50_us']:.1f} | {s['p95_us']:.1f} | {s['mean_us']:.1f}"

    def share(v: Any) -> str:
        return "-" if v is None else f"{v:.1f}"

    lines: List[str] = ["## Time per view, measured (microseconds)", "",
                        f"{bd['views']} test views, {bd['warmup']} warm-up calls not timed, each timing repeated "
                        f"{bd['timing_passes']} times (the per-view median over the passes is kept). Shares are of the "
                        "mean per view, within the path named in the column.", "",
                        "| part | p50 | p95 | mean | share of learned CPU path (%) | share of learned GPU path (%) |",
                        "|---|---:|---:|---:|---:|---:|",
                        f"| feature build, 185's pose_features (CPU, one pose) | {cells(p['feature_build_cpu'])} | "
                        f"{share(sc.get('feature_build_cpu'))} | {share(sg.get('feature_build_cpu'))} |",
                        f"| network, ONNX on CPU, batch 1 | {cells(p['network_onnx_cpu_batch1'])} | "
                        f"{share(sc.get('network_onnx_cpu_batch1'))} | - |"]
    if isinstance(gpu_b1, dict):
        lines.append(f"| network, GPU, batch 1, transfers included | {cells(gpu_b1)} | - | "
                     f"{share(sg.get('network_gpu_batch1'))} |")
        bat = gpu["batched"]
        lines.append(f"| network, GPU, batched ({bat['views']} views), per view (p50 of reps) | "
                     f"{bat['per_view_p50_us']:.1f} | - | - | - | - |")
    else:
        lines.append(f"| network, GPU | not measured | - | - | - | - |")
    lines.append(f"| pose table lookup (CPU, one pose) | {cells(p['pose_table_lookup_cpu'])} | - | - |")
    fast = p["feature_build_fast_cpu"]
    if isinstance(fast, dict):
        lines.append(f"| feature build, fast Python version (CPU, one pose, comparable with 185's row) | "
                     f"{cells(fast)} | {share(bd['shares_learned_cpu_fast_features_percent'].get('feature_build_fast_cpu'))}"
                     " | - |")
        lines.append(f"| feature build, fast Python version (compute only, inputs pre-converted) | "
                     f"{cells(p['feature_build_fast_compute_only_cpu'])} | - | - |")
    else:
        lines.append(f"| feature build, fast Python version | not reported | - | - | - | - |")
    lines.append("")
    if isinstance(fast, dict):
        lines.append(f"Learned CPU path with the fast feature build (shares of its mean): " + ", ".join(
            f"{k} {share(v)} %" for k, v in bd["shares_learned_cpu_fast_features_percent"].items()) + ".")
    else:
        lines.append(f"The fast feature version was not reported: {fast}.")
    gpu_line = gpu.get("method") or f"none ({gpu.get('status', '')})"
    lines += ["", f"GPU runtime timed: {gpu_line}.", ""]
    lines += ["Validity of each part: " + "; ".join(f"{k}: {v}" for k, v in bd["validity"].items()) + ".", ""]
    splat = bd["splat_pass"]
    rough = splat["rough_wall_us_per_view"]
    lines += ["**Splat pass (sort and raster).** " + splat["statement"] + ".",
              f"Rough upper figure, labelled rough: {_f(rough['min'], 0)} to {_f(rough['max'], 0)} us per view "
              f"(mean {_f(rough['mean'], 0)} us over {rough['runs']} runs). " + splat["rough_note"], ""]
    names = {"feature_build_cpu": "the feature build", "network_onnx_cpu_batch1": "the CPU network (ONNX, batch 1)"}
    measured_cpu = {k: v for k, v in sc.items() if v is not None}
    top = max(measured_cpu, key=lambda k: measured_cpu[k])
    feat_mean = p["feature_build_cpu"]["mean_us"]
    onnx_mean = p["network_onnx_cpu_batch1"]["mean_us"]
    learned_total = feat_mean + onnx_mean
    lines += ["**Reading.** For the learned arm on the CPU, " + names[top] + " costs most per view: "
              f"{measured_cpu[top]:.0f} % of the measured time."]
    if rough["mean"] is not None and learned_total > 0:
        k_times = rough["mean"] / learned_total
        lines.append(f"The splat pass is not measured; its rough upper figure ({rough['mean']:.0f} us per view, rough) "
                     f"is about {k_times:.0f} times the learned path, so it is very likely the largest part overall.")
    else:
        lines.append("The splat pass is not measured, and no rough figure was available.")
    if isinstance(gpu_b1, dict):
        bat = gpu["batched"]["per_view_p50_us"]
        verdict = ("at batch 1 the GPU loses to the CPU for this small network, because the transfers cost more "
                   "than the compute" if gpu_b1["mean_us"] > onnx_mean else
                   "at batch 1 the GPU is faster than the CPU here")
        lines.append(f"On the GPU at batch 1, with transfers, the network takes {gpu_b1['mean_us']:.1f} us per view "
                     f"on average, against {onnx_mean:.1f} us on the CPU; {verdict}. Batched on the GPU it takes "
                     f"{bat:.1f} us per view.")
    else:
        lines.append(f"The GPU part was not measured ({gpu.get('status', '')}).")
    lines.append("So inference should run where its answer is used: the CPU culling needs one cutoff per pose, so "
                 "the batch-1 CPU path is the one that counts for this use. "
                 + ("The feature build, not the network, is the cost to fix first."
                    if top == "feature_build_cpu" else "The network is the cost to fix first."))
    if isinstance(fast, dict):
        avoid = 100.0 * (1.0 - fast["mean_us"] / feat_mean)
        lines.append(f"Of the feature time in 185 ({feat_mean:.0f} us per view on average), "
                     f"about {avoid:.0f} % was avoidable in Python alone: the same 30 features, built from precomputed "
                     f"polynomial coefficients and plain Python floats, take {fast['mean_us']:.1f} us per view "
                     f"(same conversion and indexing in both rows), a speed-up of "
                     f"{bd['fast_features_speed_ratio_185_over_fast']:.1f} times. A native (C++) version would be faster "
                     f"still; that is not measured here.")
    else:
        lines.append(f"The fast feature version was not reported: {fast}.")
    lines.append("")
    return lines


def _f(x: Any, nd: int = 3) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if not math.isfinite(v) else f"{v:.{nd}f}"


# -- 05 summary (the deciding stage) ------------------------------------------------------------------

def render(ctx: Context, result: Any, gate_rows: List[Dict[str, float]], results: List[Dict[str, Any]],
           curve: List[Dict[str, Any]], matched: List[Dict[str, Any]], record: Dict[str, Any],
           pred_check: Dict[str, float], n_expected: int, breakdown: Dict[str, Any]) -> str:
    yn = {1.0: "yes", 0.0: "no"}
    feat_ms = breakdown["parts_us"]["feature_build_cpu"]["mean_us"]
    lines: List[str] = [
        f"# Idea 193 summary ({ctx.mode} run): splat cutoff trade-off curve", "",
        DECLARED, "",
        f"**Validity (gate, deciding): {result.verdict}.** {result.detail}", "",
        "**Scope.** Bunny-derived splats, 256 x 256, one mesh. Counted tile keys (sort keys) against no cutoff. "
        "No time claim. The test views are the ones idea 185 already read twice.", "",
        "**Raw values.** Network heads: 185's raw graph (pre-margin), run on the CPU. Pose table and constant: "
        "185's raw cutoffs (pre-margin), recomputed by 185's own functions. Each margin is added and clipped to 1. "
        "The grid arm's scalar column carries the scalar head at the same margin and is not scored.", "",
        "Pre-margin check (max abs difference to 185's stored predictions): "
        + ", ".join(f"{k} {v:.1e}" for k, v in pred_check.items()) + ".", "",
        f"185 record (test views): no-cutoff keys {record['b0_keys']:.0f}, oracle keys {record['oracle_keys']:.0f}.", "",
        "## Validity rows (one per evaluator run)", "",
        "| run | finished, all views | b0 equal to 185 | oracle equal to 185 | scored views | exit code |",
        "|---|---|---|---|---:|---:|",
    ]
    for r, g in zip(results, gate_rows):
        lines.append(f"| {r['name']} | {yn[g['finished_all_views']]} | {yn[g['b0_equal_185']]} | "
                     f"{yn[g['oracle_equal_185']]} | {r['scored_views']} of {n_expected} | "
                     f"{'killed' if r['exit_code'] is None else r['exit_code']} |")
    lines += ["", "## Curve (per arm and margin)", "",
              "The evaluator caps PSNR at 200 dB. Lossless views sit at the cap and pull the mean up, so the median "
              "and the count at the cap are shown beside the mean.", "",
              "| arm | margin | margin source | removal (%) | views at 40 dB | views at 35 dB | views at 30 dB | "
              "worst PSNR (dB) | mean PSNR (dB) | median PSNR (dB) | views at cap |",
              "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for c in curve:
        lines.append(f"| {c['arm']} | {c['margin']:.4f} | {c['label']} | {_f(c['removal_pct'], 2)} | "
                     f"{_f(c['share_40db'], 4)} | {_f(c['share_35db'], 4)} | {_f(c['share_30db'], 4)} | "
                     f"{_f(c['worst_psnr_db'], 2)} | {_f(c['mean_psnr_db'], 2)} | {_f(c['median_psnr_db'], 2)} | "
                     f"{int(c['views_at_cap'])} |")
    if not curve:
        lines.append("| (no finished run) | - | - | - | - | - | - | - | - | - | - |")
    lines += ["", "## Matched quality (largest removal per arm at each level)", ""]
    for m in matched:
        lines += [f"**{m['name']}**: at least {100 * m['share']:.0f} % of the test views at {m['psnr_db']:.0f} dB or more.",
                  "", "| arm | largest removal (%) | margin | margin source |", "|---|---:|---:|---|"]
        for arm, b in m["best"].items():
            if b is None:
                lines.append(f"| {arm} | none (no margin meets the level) | - | - |")
            else:
                lines.append(f"| {arm} | {b['removal_pct']:.2f} | {b['margin']:.4f} | {b['label']} |")
        for net, v in m["net_minus_table_points"].items():
            lines.append(f"| {net} minus {REF_ARM} | {'n/a' if v is None else f'{v:+.2f} points'} | - | - |")
        lines.append("")
    lines += render_breakdown(breakdown)
    lines += ["## Limits", "",
              "- The 309 test views were already read twice by idea 185: this is a description of those views, "
              "not fresh evidence.",
              f"- Counted sort keys, not time. The feature build takes {feat_ms:.1f} us per view in this run (see the "
              "time table above); a time claim needs the rest of the path timed in the same way.",
              "- One mesh (bunny splats), 256 x 256.", "",
              "A passing validity gate means the measurement is valid. It never means that a method wins.", ""]
    return "\n".join(lines)


def body_summary(ctx: Context) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = ctx.out["results"]
    n_expected = int(ctx.out["n_expected"])
    record = ctx.out["record"]
    gate_rows: List[Dict[str, float]] = []
    for r in results:
        gate_rows.append({
            "unit": r["name"],
            "pins_match": 1.0 if ctx.out["pins_match"] else 0.0,
            "finished_all_views": 1.0 if (r["exit_code"] == 0 and r["scored_views"] == n_expected) else 0.0,
            "b0_equal_185": 1.0 if _same(r["b0_keys"], record["b0_keys"]) else 0.0,
            "oracle_equal_185": 1.0 if _same(r["oracle_keys"], record["oracle_keys"]) else 0.0,
        })
    result = GATE_SPEC.evaluate(gate_rows, expected=len(results))

    curve: List[Dict[str, Any]] = []
    for r in results:
        if r["exit_code"] != 0 or r["scored_views"] != n_expected or r["arm_keys"] is None or r["b0_keys"] is None:
            continue
        curve.append({"arm": r["arm"], "margin": r["margin"], "label": r["label"], "run": r["name"],
                      **CC.arm_summary(r["psnr"], r["arm_keys"], r["b0_keys"])})
    arms = list(ctx.p["arms"])
    matched: List[Dict[str, Any]] = []
    for lv in CFG["quality_levels"]:
        best = CC.matched_quality(curve, arms, float(lv["psnr_db"]), float(lv["share"]))
        diffs = {a: CC.points_minus(best, a, REF_ARM) for a in NET_ARMS if a in arms and REF_ARM in arms}
        matched.append({"name": lv["name"], "psnr_db": float(lv["psnr_db"]), "share": float(lv["share"]),
                        "best": best, "net_minus_table_points": diffs})

    for c in curve:
        tag = c["run"]  # the run name is unique; a margin-based tag could collide for close margins
        ctx.metrics[f"removal_pct_{tag}"] = float(c["removal_pct"])
        ctx.metrics[f"share_40db_{tag}"] = float(c["share_40db"])
        ctx.metrics[f"share_35db_{tag}"] = float(c["share_35db"])
        ctx.metrics[f"share_30db_{tag}"] = float(c["share_30db"])
    for m in matched:
        for arm, b in m["best"].items():
            if b is not None:
                ctx.metrics[f"matched_{m['name']}_{arm}_removal_pct"] = float(b["removal_pct"])
        for net, v in m["net_minus_table_points"].items():
            if v is not None:
                ctx.metrics[f"matched_{m['name']}_{net}_minus_table_points"] = float(v)

    reports = ctx.root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    curve_path = reports / "curve.csv"
    with curve_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["arm", "margin", "margin_source", "evaluator_run", "tile_keys", "removal_pct", "share_40db",
                    "share_35db", "share_30db", "worst_psnr_db", "mean_psnr_db", "median_psnr_db", "views_at_cap"])
        for c in curve:
            w.writerow([c["arm"], f"{c['margin']:.9g}", c["label"], c["run"], f"{c['tile_keys']:.0f}",
                        f"{c['removal_pct']:.4f}", f"{c['share_40db']:.4f}", f"{c['share_35db']:.4f}",
                        f"{c['share_30db']:.4f}", f"{c['worst_psnr_db']:.4f}", f"{c['mean_psnr_db']:.4f}",
                        f"{c['median_psnr_db']:.4f}", f"{int(c['views_at_cap'])}"])
    report = reports / "summary.md"
    report.write_text(render(ctx, result, gate_rows, results, curve, matched, record, ctx.out["pred_check"],
                             n_expected, ctx.out["breakdown"]), encoding="utf-8")
    print(f"  validity: {result.verdict} ({result.passed}/{result.total} evaluator runs)", flush=True)
    if ctx.mode == "quick":
        raise Incomplete("quick run: two margins on the quick dataset, wiring only, never a verdict")
    return ctx.decide_gate(result, report="reports/summary.md", note=DECLARED)


# -- wiring -------------------------------------------------------------------------------------------

PARAMS = Params(
    full=dict(margins=list(CFG["margins"]), arms=list(CFG["arms"]), include_own=True),
    quick=dict(margins=list(CFG["quick_margins"]), arms=list(CFG["quick_arms"]), include_own=False),
    common=dict(splats=int(CFG["splats"]), res=int(CFG["res"]), calibration_level=float(CFG["calibration_level"]),
                warmup=int(CFG["warmup"])),
)
STAGES = [
    _stage("source", body_source, "idea 185's files and modules present and pinned; its checkpoint; its record"),
    _stage("predictions", body_predictions,
           "raw cutoffs (185's raw graph, CPU batch 1) plus margins; one CSV per arm and margin"),
    _stage("eval", body_eval, "nosp_splat_datagen --eval on each CSV, each run killed at its limit"),
    _stage("breakdown", body_breakdown,
           "measured time per view by part: feature build (185 and fast), network on CPU and GPU, pose table"),
    _stage("summary", body_summary, "validity gate, curve.csv, matched-quality read, reports/summary.md"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["breakdown"])


def _main(argv: List[str]) -> int:
    introspect = "--list" in argv or "--describe-gate" in argv
    full, quick = "--full" in argv, "--quick" in argv
    if full and quick:
        print("use --quick (smoke) or --full (long), not both", flush=True)
        return 1
    if not introspect and not (full or quick):
        print("usage: run_all.bat --quick | --full   (--full is required for the long run; --list shows the stages)",
              flush=True)
        return 1
    if full:
        print("FULL RUN: 32 evaluator runs of 309 views (about 45 s each). The evaluator runs on the CPU; the "
              "breakdown stage also times GPU inference. Long; stages resume.", flush=True)
        for name, rec in CFG["stages"].items():
            print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                  f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
