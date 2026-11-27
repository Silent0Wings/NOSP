"""Idea 202 -- convolutional head for the splat depth cutoff (a measurement; reads idea 185's output; trains one small
head on the CUDA GPU only).

  run_all.bat --quick     two margins (k) and the pose table, on idea 33's quick dataset: wiring only
  run_all.bat --full      every arm at every margin on idea 33's full dataset (--full is required)
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_source ... 06_summary):

  source     idea 185's files and modules present and pinned; 185's record sums; test and selection views
  train      the convolutional head, CUDA only (refuses the CPU: the flow ends INCOMPLETE without CUDA)
  export     ONNX export and parity check; one prediction CSV per k; 185's arms (scalar, grid, table, constant)
  eval       nosp_splat_datagen --eval on each CSV, on the test views; each run killed at its limit
  breakdown  measured time per view by part; the GPU part is required (INCOMPLETE without the CUDA provider)
  summary    validity gate (GateSpec, one row per evaluator run), curve.csv, summary.md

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

sys.dont_write_bytecode = True  # no __pycache__ in idea 185's or 193's folders, or here

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402  (_shared, read only)
import export_predict as EP  # noqa: E402  (this idea's export and timing helpers)
import train_conv as TC  # noqa: E402  (this idea's training; CUDA only)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
DATAGEN = "nosp_splat_datagen.exe"
GRID_CELLS = 64
PRED_TOL = 1e-6  # 185 writes predictions with 9 significant digits
TEST_VIEWS = int(CFG["test_views"])
TIMING_PASSES = int(CFG["timing_passes"])
CONV = "network_conv"
REF_ARM = "pose_table"
ORACLE = "oracle"
ORACLE_LABEL = "best possible with one cutoff per view (scalar oracle)"
GRID_ORACLE = "grid_oracle"
GRID_ORACLE_LABEL = "best possible per tile (grid oracle)"
DECLARED = "MEASUREMENT ONLY. PASS means the curve is valid, never that a method wins."
GATE = (
    "Idea 202 validity gate (measurement only). Validity: for every evaluator run (one per arm and margin), the pins "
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
        t0 = time.time()
        out = with_timeout(name, lambda: body(ctx), limit(name))
        out[f"elapsed_{name}_s"] = round(time.time() - t0, 2)
        return out
    return Stage(name, fn, doc)


# -- paths, pins, modules -----------------------------------------------------------------------------

def source_dir(mode: str) -> Path:
    return REPO / CFG["source_dirs"][mode]


def _base(path_text: str) -> str:
    return str(path_text).replace("\\", "/").split("/")[-1]


def pin_targets(mode: str) -> Dict[str, Path]:
    src = source_dir(mode)
    out: Dict[str, Path] = {k: src / rel for k, rel in CFG["source_files"].items()}
    out.update({f"module_{k}": REPO / rel for k, rel in CFG["source_modules"].items()})
    out.update({f"module_{k}": REPO / rel for k, rel in CFG["reused_helpers"].items()})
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
    """Idea 185's calibrate and baselines by path. baselines.py does `from calibrate import ...`, so the plain name must
    point at the module loaded here, in this process only; anything else is refused."""
    cal = load_by_path("idea185_calibrate_for_202", REPO / CFG["source_modules"]["calibrate"])
    sys.modules.setdefault("calibrate", cal)
    if sys.modules["calibrate"] is not cal:
        raise fc.StepFailed("a different module already holds the name 'calibrate'; baselines.py would load it")
    bl = load_by_path("idea185_baselines_for_202", REPO / CFG["source_modules"]["baselines"])
    return cal, bl


# 193's curve helpers and fast features, read by path (never edited; 193 is a measurement folder too).
CC = load_by_path("idea193_curve_core_for_202", REPO / CFG["reused_helpers"]["curve_core"])
FF = load_by_path("idea193_fast_features_for_202", REPO / CFG["reused_helpers"]["fast_features"])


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
    if not EP.cuda_available():
        raise Incomplete("no CUDA device visible to torch: the convolutional head is trained and its GPU rows are timed "
                         "on CUDA only, so the run stops here, at the source stage (nothing else was run)")

    src = source_dir(mode)
    f = {k: src / rel for k, rel in CFG["source_files"].items()}
    with np.load(f["arrays"]) as z:
        arrs = {k: np.array(z[k]) for k in z.files}
    test = np.asarray(arrs["idx_test"], dtype=np.int64)
    sel = np.asarray(arrs["idx_selection"], dtype=np.int64)
    cal = np.asarray(arrs["idx_calibration"], dtype=np.int64)
    train_idx = np.asarray(arrs["idx_train"], dtype=np.int64)
    view = np.asarray(arrs["view_id"], dtype=np.int64)
    problems = EP.check_disjoint({"train": train_idx, "selection": sel, "calibration": cal, "test": test})
    if problems:
        raise Incomplete("the train, selection, calibration and test index sets must be pairwise disjoint: "
                         + "; ".join(problems))
    test_ids = [int(v) for v in view[test]]
    if len(set(test_ids)) != len(test_ids):
        raise fc.StepFailed("duplicate test view ids in 185's arrays")
    if mode == "full" and len(test_ids) != TEST_VIEWS:
        raise fc.StepFailed(f"the full run has {len(test_ids)} test views, expected {TEST_VIEWS}")
    split = json.loads(f["split"].read_text(encoding="utf-8"))
    if sorted(int(v) for v in split["view_ids"]["test"]) != sorted(test_ids):
        raise fc.StepFailed("185's split.json test ids differ from its arrays.npz")
    sel_ids = [int(v) for v in view[sel]]
    if sorted(int(v) for v in split["view_ids"]["selection"]) != sorted(sel_ids):
        raise fc.StepFailed("185's split.json selection ids differ from its arrays.npz")
    cal_key = CFG["own_k"]["split_name"]
    cal_ids = [int(v) for v in view[cal]]
    if sorted(int(v) for v in split["view_ids"][cal_key]) != sorted(cal_ids):
        raise fc.StepFailed("185's split.json calibration ids differ from its arrays.npz (idx_calibration)")
    cal_json = json.loads(f["calibrate"].read_text(encoding="utf-8"))
    level = float(CFG["calibration_level"])
    if abs(float(cal_json["level"]) - level) > 1e-12:
        raise fc.StepFailed(f"185 calibrated at {cal_json['level']}, this idea reads {level}")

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
    print(f"  {len(test_ids)} test views, {len(sel_ids)} selection views; 185 record: b0 {record['b0_keys']:.0f}, "
          f"oracle {record['oracle_keys']:.0f}", flush=True)
    return {"dataset": str(REPO / CFG["dataset"][mode]), "arrays": str(f["arrays"]), "test_ids": test_ids,
            "record": record, "own_margins": own, "pins_match": True,
            "raw_graph": str(f["raw_graph"]), "deployed_csv": str(f["deployed_csv"]),
            "base_const_csv": str(f["base_const_csv"]), "base_table_csv": str(f["base_table_csv"])}


# -- 02 train (CUDA only) -----------------------------------------------------------------------------

def body_train(ctx: Context) -> Dict[str, Any]:
    try:
        res = TC.train(Path(ctx.out["arrays"]), ctx.stage_dir, CFG["conv"], list(ctx.p["seeds"]),
                       int(ctx.p["epochs"]))
    except TC.NoCudaError as exc:
        raise Incomplete(f"training refused: {exc}. The flow never trains on the CPU; run it on a machine with CUDA "
                         "(torch with CUDA) to finish this idea.") from exc
    print(f"  chosen seed {res['chosen_seed']}, weights sha256 {res['weights_sha256'][:12]}..., "
          f"{res['elapsed_seconds']:.1f} s", flush=True)
    return {"weights": res["chosen_file"], "weights_sha256": res["weights_sha256"],
            "chosen_seed": res["chosen_seed"], "train_log": res["train_log"],
            "train_elapsed_s": res["elapsed_seconds"]}


# -- 03 export: ONNX, parity, prediction CSVs for every arm and margin --------------------------------

DEEPER_LABEL = "deeper cut (cutoff lowered by this amount)"


def deeper_cut(values, d: float) -> np.ndarray:
    """A cutoff lowered by d and clipped to [0, 1]: more keys removed, more quality lost. d must be finite and > 0."""
    dd = float(d)
    if not np.isfinite(dd) or dd <= 0.0:
        raise ValueError(f"a deeper cut must be a finite number > 0, got {d}")
    return np.clip(np.asarray(values, dtype=np.float64) - dd, 0.0, 1.0)


def margins_for_arm(listed: Sequence[float], own: float, include_own: bool) -> List[Tuple[float, str]]:
    return CC.margins_for_arm(listed, own, include_own)


def body_export(ctx: Context) -> Dict[str, Any]:
    src = ctx.out
    p = ctx.p
    stage = ctx.stage_dir
    cal_mod, bl_mod = load_185()
    level = float(CFG["calibration_level"])
    with np.load(src["arrays"]) as z:
        arrs = {k: np.array(z[k]) for k in z.files}
    test = np.asarray(arrs["idx_test"], dtype=np.int64)
    view = np.asarray(arrs["view_id"], dtype=np.int64)[test]
    feats = np.asarray(arrs["features"], dtype=np.float32)[test]
    own = src["own_margins"]
    runs: List[Dict[str, Any]] = []

    # 1. The convolutional head: ONNX, parity against torch, then one CSV per multiplier k.
    onnx_path = stage / "conv_cells.onnx"
    EP.export_onnx(Path(src["weights"]), CFG["conv"], onnx_path)
    t_out = EP.torch_cells(Path(src["weights"]), CFG["conv"], feats)
    o_out = EP.run_batch1(EP.session(onnx_path, ["CPUExecutionProvider"]), feats)
    parity = EP.parity_max_abs(t_out, o_out)
    if parity > float(CFG["parity_tolerance"]):
        raise fc.StepFailed(f"torch and ONNX Runtime differ by {parity:.3g} (tolerance {CFG['parity_tolerance']})")
    cut, mar = EP.split_cells(o_out)

    # The own k: calibration views only (never the test or selection views), fixed rule, computed before any test
    # view is scored.
    ok_cfg = CFG["own_k"]
    cal_idx = np.asarray(arrs[ok_cfg["split_key"]], dtype=np.int64)
    cal_feats = np.asarray(arrs["features"], dtype=np.float32)[cal_idx]
    cal_out = EP.run_batch1(EP.session(onnx_path, ["CPUExecutionProvider"]), cal_feats)
    cal_cut, cal_mar = EP.split_cells(cal_out)
    cal_target = np.asarray(arrs["t_grid"], dtype=np.float64)[cal_idx]
    own_k_res = EP.own_k_rule(cal_cut, cal_mar, cal_target,
                              EP.fine_ks(float(ok_cfg["lo"]), float(ok_cfg["hi"]), float(ok_cfg["step"])),
                              float(ok_cfg["share"]))
    if own_k_res["own_k"] is None:
        # No k on the grid reaches the share (a barely trained margin, as in the quick run): the own point is taken at the
        # largest k of the grid and labelled as capped; the share it covers is printed. The arm is never dropped silently.
        own_k_res["own_k"] = float(ok_cfg["hi"])
        own_k_res["capped"] = True
        print(f"  NOTE: no k on the grid {ok_cfg['lo']}..{ok_cfg['hi']} covers {100 * ok_cfg['share']:.1f} % of the "
              f"calibration views; the own point is capped at k = {ok_cfg['hi']} "
              f"(covers {100 * own_k_res['share_covered']:.2f} %)", flush=True)
    (stage / "own_k.json").write_text(json.dumps({**own_k_res, "calibration_views": int(cal_idx.size),
                                                  "rule": ok_cfg["_rule"]}, indent=2), encoding="utf-8")
    print(f"  own k {own_k_res['own_k']} (covers {100 * own_k_res['share_covered']:.2f} % of {cal_idx.size} "
          "calibration views)", flush=True)

    ks = [(float(k), f"{CONV}_m{i:02d}", "k x learned margin") for i, k in enumerate(p["k"])]
    ks.append((float(own_k_res["own_k"]), f"{CONV}_own", "own"))
    for k, name, label in ks:
        grid = EP.arm_grid(cut, mar, k)
        path = stage / f"pred_{name}.csv"
        # The scalar column is the mean of the 64 cells: written for the file's shape, not read (pred_grid is scored).
        EP.write_prediction_csv(path, view, grid.mean(axis=1), grid)
        runs.append({"name": name, "arm": CONV, "margin": float(k), "label": label,
                     "csv": str(path), "method": "pred_grid"})

    # Deeper cuts (owner, 2026-11-27, after the first full run): the k = 0 cutoff lowered by each amount.
    for j, d in enumerate(p["deeper"]):
        grid = deeper_cut(EP.arm_grid(cut, mar, 0.0), d)
        name = f"{CONV}_d{j:02d}"
        path = stage / f"pred_{name}.csv"
        EP.write_prediction_csv(path, view, grid.mean(axis=1), grid)
        runs.append({"name": name, "arm": CONV, "margin": -float(d), "label": DEEPER_LABEL,
                     "csv": str(path), "method": "pred_grid"})

    # Declared reference, not a method: the true per-tile grid of the test views (best possible per tile).
    truth_path = stage / "pred_grid_oracle.csv"
    t_grid_true = np.asarray(arrs["t_grid"], dtype=np.float64)[test]
    t_scalar_true = np.asarray(arrs["t_scalar"], dtype=np.float64)[test]
    EP.write_prediction_csv(truth_path, view, t_scalar_true, t_grid_true)
    runs.append({"name": "grid_oracle_m00", "arm": GRID_ORACLE, "margin": 0.0,
                 "label": "best possible per tile (grid oracle)", "csv": str(truth_path), "method": "pred_grid"})

    # 2. 185's arms, as in idea 193: raw values from 185's raw graph, checked against 185's stored predictions.
    arms_wanted = [a for a in p["arms"] if a != CONV]
    checks: Dict[str, float] = {}
    if arms_wanted:
        raw_s, raw_g = cal_mod._run_rows(Path(src["raw_graph"]), feats)
        dep_view, dep_s, dep_g = read_pred_csv(Path(src["deployed_csv"]))
        if not np.array_equal(dep_view, view) or dep_g is None:
            raise fc.StepFailed("185's pred_model.csv does not match the test views or lacks the grid columns")
        d_s = float(np.max(np.abs(CC.clip_unit(raw_s, own["network_scalar"]) - dep_s)))
        d_g = float(np.max(np.abs(CC.clip_unit(raw_g, own["network_grid"]) - dep_g)))
        if max(d_s, d_g) > PRED_TOL:
            raise fc.StepFailed(f"raw graph plus 185's margin does not reproduce 185's predictions "
                                f"(max {max(d_s, d_g):.3g})")
        checks.update({"network_scalar": d_s, "network_grid": d_g})
        arms = bl_mod.build_arms(arrs, level)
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
        specs = [
            {"arm": "network_scalar", "col": raw_s, "grid": None, "own": own["network_scalar"]},
            {"arm": "network_grid", "col": raw_s, "grid": raw_g, "own": own["network_grid"]},
            {"arm": "pose_table", "col": raw_table, "grid": None, "own": own["pose_table"]},
            {"arm": "constant", "col": raw_const, "grid": None, "own": own["constant"]},
        ]
        include_own = bool(p["include_own"])
        for spec in specs:
            if spec["arm"] not in arms_wanted:
                continue
            for j, (margin, label) in enumerate(margins_for_arm(p["margins"], spec["own"], include_own)):
                name = f"{spec['arm']}_m{j:02d}"
                path = stage / f"pred_{name}.csv"
                t_s = CC.clip_unit(spec["col"], margin)
                t_g = CC.clip_unit(spec["grid"], margin) if spec["grid"] is not None else None
                EP.write_prediction_csv(path, view, t_s, t_g)
                runs.append({"name": name, "arm": spec["arm"], "margin": float(margin), "label": label,
                             "csv": str(path), "method": "pred_grid" if t_g is not None else "pred_scalar"})
            for j, d in enumerate(p["deeper"]):
                name = f"{spec['arm']}_d{j:02d}"
                path = stage / f"pred_{name}.csv"
                t_s = deeper_cut(CC.clip_unit(spec["col"], 0.0), d)
                t_g = deeper_cut(CC.clip_unit(spec["grid"], 0.0), d) if spec["grid"] is not None else None
                EP.write_prediction_csv(path, view, t_s, t_g)
                runs.append({"name": name, "arm": spec["arm"], "margin": -float(d), "label": DEEPER_LABEL,
                             "csv": str(path), "method": "pred_grid" if t_g is not None else "pred_scalar"})
    print(f"  {len(runs)} prediction files; ONNX parity max abs {parity:.2e}; 185 checks: "
          + ", ".join(f"{k} {v:.1e}" for k, v in checks.items()), flush=True)
    return {"runs": runs, "pred_check": checks, "parity_max_abs": parity, "onnx": str(onnx_path),
            "own_k": own_k_res["own_k"]}


# -- 04 eval (C++ evaluator, one process per run) -----------------------------------------------------

def run_once(args: List[Any], timeout_s: float, log: Path) -> Optional[int]:
    """One evaluator run with a hard limit. Returns the exit code, or None when the run was killed at its limit."""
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
                           "oracle_keys": None, "arm_keys": None, "psnr": [], "oracle_psnr": []}
    if rc != 0 or not eval_csv.is_file():
        return out
    table = read_eval_rows(eval_csv)
    used = table.get(run["method"], {})
    scored = [v for v in test_ids if v in used and _ok_psnr(used[v])]
    out["scored_views"] = len(scored)
    if len(scored) == len(test_ids):
        out["psnr"] = [float(used[v]["psnr"]) for v in test_ids]
        orc = table.get("oracle_scalar", {})
        if all(v in orc and _ok_psnr(orc[v]) for v in test_ids):
            out["oracle_psnr"] = [float(orc[v]["psnr"]) for v in test_ids]
    out["b0_keys"] = keys_sum(table, "b0_frustum", test_ids)
    out["oracle_keys"] = keys_sum(table, "oracle_scalar", test_ids)
    out["arm_keys"] = keys_sum(table, run["method"], test_ids)
    return out


def body_eval(ctx: Context) -> Dict[str, Any]:
    exe = fc.BIN / DATAGEN
    test_ids = [int(v) for v in ctx.out["test_ids"]]
    n_expected = TEST_VIEWS if ctx.mode == "full" else len(test_ids)
    budget = limit("eval") - 60.0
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


# -- 05 breakdown (measured time per view by part; reported, never decides) ---------------------------

def _mm(vals: List[float]) -> Dict[str, Optional[float]]:
    return {"runs": len(vals), "min": min(vals) if vals else None, "max": max(vals) if vals else None,
            "mean": (sum(vals) / len(vals)) if vals else None}


def body_breakdown(ctx: Context) -> Dict[str, Any]:
    src = ctx.out
    onnx_path = Path(src["onnx"])
    if not EP.cuda_available():  # the source stage already checks this; kept as a guard
        raise Incomplete("GPU rows not measured: torch sees no CUDA device")

    cal_mod, bl_mod = load_185()
    fe = load_by_path("idea185_features_for_202", REPO / CFG["source_modules"]["features"])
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

    def feature_185(k: int) -> None:
        i = int(test[k])
        fe.pose_features(pos[i:i + 1], tgt[i:i + 1], up[i:i + 1], median)

    feat185 = EP.pct_stats(EP.time_us(feature_185, ids, warm, TIMING_PASSES), TIMING_PASSES)

    ref = fe.pose_features(pos[test], tgt[test], up[test], median)
    rows_pos, rows_tgt, rows_up = pos[test].tolist(), tgt[test].tolist(), up[test].tolist()
    fast_all = np.asarray([FF.pose_features_one(rows_pos[k], rows_tgt[k], rows_up[k], median) for k in ids],
                          dtype=np.float64)
    fast_diff = float(np.max(np.abs(fast_all - ref.astype(np.float64))))
    if fast_diff <= 1e-6:
        def fast_one(k: int) -> None:
            i = int(test[k])
            np.asarray(FF.pose_features_one(pos[i].tolist(), tgt[i].tolist(), up[i].tolist(), median),
                       dtype=np.float32)[None, :]

        def fast_compute_one(k: int) -> None:
            FF.pose_features_one(rows_pos[k], rows_tgt[k], rows_up[k], median)

        feat_fast: Any = EP.pct_stats(EP.time_us(fast_one, ids, warm, TIMING_PASSES), TIMING_PASSES)
        feat_fast_compute: Any = EP.pct_stats(EP.time_us(fast_compute_one, ids, warm, TIMING_PASSES), TIMING_PASSES)
        feature_part: Dict[str, Any] = feat_fast
        feature_name = "feature build, fast Python version (idea 193, equal to 185 on the test views)"
    else:
        feat_fast = f"fast features differ from 185: not used (max abs diff {fast_diff:.3g})"
        feat_fast_compute = feat_fast
        feature_part = feat185
        feature_name = "feature build, idea 185's pose_features (fast version not used)"

    # Network on the CPU: ONNX Runtime, batch 1 and batched (the CPU rows).
    sess_cpu = EP.session(onnx_path, ["CPUExecutionProvider"])

    def cpu_one(k: int) -> None:
        sess_cpu.run([EP.OUTPUT], {EP.INPUT: feats[k:k + 1]})

    def cpu_whole() -> float:
        return EP.timed_whole(lambda: sess_cpu.run([EP.OUTPUT], {EP.INPUT: feats}))

    net_cpu = EP.pct_stats(EP.time_us(cpu_one, ids, warm, TIMING_PASSES), TIMING_PASSES)
    net_cpu_batched = EP.batched_stats(cpu_whole, n)

    # Network on the GPU: torch on CUDA (the GPU rows), synchronized around each timed call, warm-up excluded.
    net_torch = EP.torch_cuda_net(Path(src["weights"]), CFG["conv"], feats.shape[1])
    gpu_torch = EP.time_torch_cuda(net_torch, feats, warm, TIMING_PASSES)
    net_gpu = gpu_torch["batch1"]
    net_gpu_batched = gpu_torch["batched"]

    # Optional extra row: ONNX Runtime's CUDA provider, only when it is installed here.
    sess_ort_gpu = EP.gpu_session(onnx_path)
    if sess_ort_gpu is not None:
        def ort_gpu_one(k: int) -> None:
            sess_ort_gpu.run([EP.OUTPUT], {EP.INPUT: feats[k:k + 1]})

        def ort_gpu_whole() -> float:
            return EP.timed_whole(lambda: sess_ort_gpu.run([EP.OUTPUT], {EP.INPUT: feats}))

        ort_gpu_b1: Any = EP.pct_stats(EP.time_us(ort_gpu_one, ids, warm, TIMING_PASSES), TIMING_PASSES)
        ort_gpu_batched: Any = EP.batched_stats(ort_gpu_whole, n)
        gpu_note = ("GPU rows: torch on CUDA; ONNX Runtime's CUDA provider is also timed as an extra row "
                    f"({', '.join(sess_ort_gpu.get_providers())}).")
    else:
        ort_gpu_b1 = ort_gpu_batched = None
        gpu_note = ("GPU rows: torch on CUDA; ONNX Runtime's CUDA provider is not installed in this environment.")
    gpu_providers = sess_ort_gpu.get_providers() if sess_ort_gpu is not None else []

    # 185's pose table lookup, as idea 193 times it (one pose per call).
    t = np.asarray(arrs["t_scalar"], dtype=np.float64)
    shell = np.asarray(arrs["shell_code"])
    unit = np.asarray(arrs["unit_dir"], dtype=np.float64)
    tr = np.asarray(arrs["idx_train"], dtype=np.int64)

    def table_one(k: int) -> None:
        bl_mod.table_pred(t, unit, shell, tr, np.array([int(test[k])]))

    table = EP.pct_stats(EP.time_us(table_one, ids, warm, TIMING_PASSES), TIMING_PASSES)

    fp = feature_part["mean_us"]
    learned_cpu = CC.shares({"feature_build": fp, "network_cpu_batch1": net_cpu["mean_us"]})
    learned_gpu = CC.shares({"feature_build": fp, "network_gpu_torch_batch1": net_gpu["mean_us"]})
    table_share = CC.shares({"pose_table_lookup": table["mean_us"]})

    n_expected = int(src["n_expected"])
    rough = [float(r["wall_s"]) * 1e6 / n_expected for r in src["results"]
             if r.get("exit_code") == 0 and float(r.get("wall_s", 0.0)) > 0.0]
    splat = {
        "measured": False,
        "statement": ("the evaluator counts sort keys and does not time the splat pass; the time saved by a cutoff "
                      "is therefore not measured here, and no speed-up in time is claimed"),
        "rough_wall_us_per_view": _mm(rough),
        "rough_note": ("ROUGH upper figure: wall time of one evaluator run divided by its views. Each run renders "
                       "every method in its CSV, loads the mesh and computes PSNR, so it is not per arm and not "
                       "sort or raster time alone."),
    }
    bd = {"views": n, "warmup": warm, "timing_passes": TIMING_PASSES,
          "gpu_note": gpu_note, "gpu_method": gpu_torch["method"], "gpu_providers": gpu_providers,
          "parts_us": {"feature_build": feature_part, "feature_build_185": feat185,
                       "feature_build_fast": feat_fast, "feature_build_fast_compute_only": feat_fast_compute,
                       "network_cpu_batch1": net_cpu, "network_cpu_batched": net_cpu_batched,
                       "network_gpu_torch_batch1": net_gpu, "network_gpu_torch_batched": net_gpu_batched,
                       "network_gpu_ort_batch1": ort_gpu_b1, "network_gpu_ort_batched": ort_gpu_batched,
                       "pose_table_lookup": table},
          "feature_name": feature_name,
          "fast_features_max_abs_diff_to_185": fast_diff,
          "shares_learned_cpu_percent": learned_cpu, "shares_learned_gpu_batch1_percent": learned_gpu,
          "shares_table_percent": table_share, "splat_pass": splat}
    ctx.metrics["breakdown_feature_build_mean_us"] = float(fp)
    ctx.metrics["breakdown_network_cpu_batch1_mean_us"] = float(net_cpu["mean_us"])
    ctx.metrics["breakdown_network_gpu_batch1_mean_us"] = float(net_gpu["mean_us"])
    reports = ctx.root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "breakdown.json").write_text(json.dumps(bd, indent=2, default=float), encoding="utf-8")
    print(f"  per-view means (us): feature {fp:.1f}, network CPU batch 1 {net_cpu['mean_us']:.1f}, "
          f"network GPU (torch) batch 1 {net_gpu['mean_us']:.1f}, table {table['mean_us']:.1f}", flush=True)
    print("  " + gpu_note, flush=True)
    return {"breakdown": bd}


def render_breakdown(bd: Dict[str, Any]) -> List[str]:
    p = bd["parts_us"]

    def cells(s: Any) -> str:
        if not isinstance(s, dict):
            return "- | - | -"
        return f"{s['p50_us']:.1f} | {s['p95_us']:.1f} | {s['mean_us']:.1f}"

    def share(v: Any) -> str:
        return "-" if v is None else f"{v:.1f}"

    sc = bd["shares_learned_cpu_percent"]
    sg = bd["shares_learned_gpu_batch1_percent"]
    feat = p["feature_build"]
    lines: List[str] = [
        "## Time per view, measured (microseconds)", "",
        f"{bd['views']} test views, {bd['warmup']} warm-up calls not timed, each timing repeated {bd['timing_passes']} "
        "times (the per-view median over the repeats is kept). Shares are of the mean per view, within the learned "
        "path named in the column.", "",
        "| part | p50 | p95 | mean | share of learned CPU path (%) | share of learned GPU path (%) |",
        "|---|---:|---:|---:|---:|---:|",
        f"| {bd['feature_name']} (CPU, one pose) | {cells(feat)} | {share(sc.get('feature_build'))} | "
        f"{share(sg.get('feature_build'))} |",
        f"| convolutional head, ONNX on CPU, batch 1 | {cells(p['network_cpu_batch1'])} | "
        f"{share(sc.get('network_cpu_batch1'))} | - |",
        f"| convolutional head, ONNX on CPU, batched ({p['network_cpu_batched']['views']} views), per view | "
        f"{p['network_cpu_batched']['per_view_p50_us']:.1f} (p50 of repeats) | - | - | - | - |",
        f"| convolutional head, GPU rows: torch on CUDA, batch 1, transfers included | "
        f"{cells(p['network_gpu_torch_batch1'])} | - | {share(sg.get('network_gpu_torch_batch1'))} |",
        f"| convolutional head, GPU rows: torch on CUDA, batched ({p['network_gpu_torch_batched']['views']} views), "
        f"per view | {p['network_gpu_torch_batched']['per_view_p50_us']:.1f} (p50 of repeats) | - | - | - | - |",
    ]
    ort_b1 = p.get("network_gpu_ort_batch1")
    if isinstance(ort_b1, dict):
        lines += [
            f"| extra row: ONNX Runtime CUDA provider, batch 1, transfers included | {cells(ort_b1)} | - | - |",
            f"| extra row: ONNX Runtime CUDA provider, batched ({p['network_gpu_ort_batched']['views']} views), per view | "
            f"{p['network_gpu_ort_batched']['per_view_p50_us']:.1f} (p50 of repeats) | - | - | - | - |",
        ]
    lines += [
        f"| pose table lookup (CPU, one pose, for comparison) | {cells(p['pose_table_lookup'])} | - | - |",
        "",
        bd["gpu_note"],
        f"GPU method: {bd['gpu_method']}.",
        f"Feature build used in the shares: {bd['feature_name']}; 185's own pose_features took "
        f"{p['feature_build_185']['mean_us']:.1f} us per view on average for comparison.",
        "",
    ]
    splat = bd["splat_pass"]
    rough = splat["rough_wall_us_per_view"]
    lines += ["**Splat pass (sort and raster).** " + splat["statement"] + ".",
              f"Rough upper figure, labelled rough: {_f(rough['min'], 0)} to {_f(rough['max'], 0)} us per view "
              f"(mean {_f(rough['mean'], 0)} us over {rough['runs']} runs). " + splat["rough_note"], ""]
    return lines


def _f(x: Any, nd: int = 3) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if not math.isfinite(v) else f"{v:.{nd}f}"


def _row(curve: List[Dict[str, Any]], arm: str, margin: float) -> Optional[Dict[str, Any]]:
    for c in curve:
        if c["arm"] == arm and abs(float(c["margin"]) - float(margin)) <= 1e-12:
            return c
    return None


# -- 06 summary (the deciding stage) ------------------------------------------------------------------

def render(ctx: Context, result: Any, gate_rows: List[Dict[str, float]], results: List[Dict[str, Any]],
           curve: List[Dict[str, Any]], matched: List[Dict[str, Any]], record: Dict[str, Any],
           pred_check: Dict[str, float], n_expected: int, breakdown: Dict[str, Any],
           elapsed: Dict[str, float]) -> str:
    yn = {1.0: "yes", 0.0: "no"}
    lines: List[str] = [
        f"# Idea 202 summary ({ctx.mode} run): convolutional head for the splat depth cutoff", "",
        DECLARED, "",
        f"Gate status: {CFG['gate_status']}.", "",
        f"**Validity (gate, deciding): {result.verdict}.** {result.detail}", "",
        f"**Scope.** Bunny-derived splats, {ctx.p['res']} x {ctx.p['res']}, one mesh. Counted tile keys (sort keys) "
        "against no cutoff. No time claim for the splat pass. The test views are the ones idea 185 already read twice; "
        "the convolutional head was trained on idea 185's training views and selected on its selection views only.", "",
        "**Raw values.** Convolutional head: the cutoff and the margin per tile cell, from its ONNX file on the CPU; "
        "the final cutoff is clip(cutoff + k x margin, 0, 1) per cell. The own k is computed on the calibration views "
        "only (rule in configs/flow.json, fixed before the run). 185 network heads: 185's raw graph (pre-margin), each "
        "margin added and clipped to 1. Pose table and constant: 185's raw cutoffs, recomputed by 185's own functions. "
        "The scalar column of the convolutional arm is not read.", "",
        "**margin_or_k.** For the convolutional arm this column is the multiplier k (the final cutoff is "
        "cutoff + k x learned margin). For the other arms it is an additive margin in cutoff units. The rows "
        "'own' are each arm's own margin, or the convolutional arm's own k. The two oracle rows are references, "
        "not methods: the scalar oracle (one cutoff per view) and the grid oracle (the true tile values).", "",
        "**Deeper cuts and looser levels (added 2026-11-27 after the first full run, on the owner's word that quality "
        "may be lost for speed).** A negative margin_or_k is a deeper cut: the arm's smallest-margin cutoff lowered by "
        "that amount (the convolutional head at k = 0), the same amounts for every arm. The levels q30_75 and q25_90 "
        "are the looser ones. The test views have been read before, so this is a description, not fresh evidence.", "",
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
    arm_names = {CONV: "convolutional head", "network_scalar": "185 scalar network",
                 "network_grid": "185 grid network", REF_ARM: "pose table", "constant": "constant",
                 ORACLE: ORACLE_LABEL, GRID_ORACLE: GRID_ORACLE_LABEL}
    lines += ["", "## Sort keys removed at each quality level (deciding read is the table; the shares are the quality cost)",
              "", "The removal is the largest one each arm reaches while keeping the stated share of views at the stated "
              "dB or better. Each gain sits beside the quality it costs.", ""]
    for m in matched:
        lines += [f"### {m['name']}: at least {100 * m['share']:.0f} % of the test views at {m['psnr_db']:.0f} dB or more",
                  "", "| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | "
                  "views at 25 dB | worst view (dB) |", "|---|---:|---:|---|---:|---:|---:|---:|---:|"]
        for arm in arm_names:
            if arm not in m["best"]:
                continue
            b = m["best"][arm]
            if b is None:
                lines.append(f"| {arm_names[arm]} | none (no margin meets the level) | - | - | - | - | - | - | - |")
                continue
            c = _row(curve, arm, b["margin"]) or {}
            lines.append(f"| {arm_names[arm]} | {b['removal_pct']:.2f} | {b['margin']:.4f} | {b['label']} | "
                         f"{_f(c.get('share_40db'), 4)} | {_f(c.get('share_35db'), 4)} | {_f(c.get('share_30db'), 4)} | "
                         f"{_f(c.get('share_25db'), 4)} | {_f(c.get('worst_psnr_db'), 2)} |")
        for label, v in m["diffs"].items():
            lines.append(f"| {label} | {'n/a' if v is None else f'{v:+.2f} points'} | - | - | - | - | - | - | - |")
        lines.append("")
    lines += ["## Curve (per arm and margin)", "",
              "The evaluator caps PSNR at 200 dB. Lossless views sit at the cap and pull the mean up, so the median "
              "and the count at the cap are shown beside the mean.", "",
              "| arm | margin_or_k | margin source | removal (%) | views at 40 dB | views at 35 dB | views at 30 dB | "
              "views at 25 dB | worst PSNR (dB) | mean PSNR (dB) | median PSNR (dB) | views at cap |",
              "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for c in curve:
        lines.append(f"| {c['arm']} | {c['margin']:.4f} | {c['label']} | {_f(c['removal_pct'], 2)} | "
                     f"{_f(c['share_40db'], 4)} | {_f(c['share_35db'], 4)} | {_f(c['share_30db'], 4)} | "
                     f"{_f(c.get('share_25db'), 4)} | {_f(c['worst_psnr_db'], 2)} | {_f(c['mean_psnr_db'], 2)} | {_f(c['median_psnr_db'], 2)} | "
                     f"{int(c['views_at_cap'])} |")
    if not curve:
        lines.append("| (no finished run) | - | - | - | - | - | - | - | - | - | - | - |")
    lines += ["", "## Worst view per arm", "", "| arm | worst view at the smallest margin (dB) | "
              "worst view at the largest margin (dB) |", "|---|---:|---:|"]
    for arm in arm_names:
        rows = sorted([c for c in curve if c["arm"] == arm], key=lambda c: c["margin"])
        if rows:
            lines.append(f"| {arm_names[arm]} | {_f(rows[0]['worst_psnr_db'], 2)} | "
                         f"{_f(rows[-1]['worst_psnr_db'], 2)} |")
    lines.append("")
    lines += render_breakdown(breakdown)
    lines += ["## Elapsed time per stage", ""]
    lines += [f"- {k.replace('elapsed_', '').replace('_s', '')}: {v:.1f} s" for k, v in sorted(elapsed.items())]
    lines += ["", "## Limits", "",
              f"- The {n_expected} test views were already read twice by idea 185: this is a description of those views, "
              "not fresh evidence.",
              "- Counted sort keys, not time. The splat pass is not timed, so no time saving is claimed.",
              f"- One mesh (bunny splats), {ctx.p['res']} x {ctx.p['res']}.",
              "- The convolutional head was trained once per seed on CUDA; the seed is chosen on the selection views.",
              "", "A passing validity gate means the measurement is valid. It never means that a method wins.", ""]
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
    oracle_done = False
    for r in results:
        if r["exit_code"] != 0 or r["scored_views"] != n_expected or r["arm_keys"] is None or r["b0_keys"] is None:
            continue
        curve.append({"arm": r["arm"], "margin": r["margin"], "label": r["label"], "run": r["name"],
                      **CC.arm_summary(r["psnr"], r["arm_keys"], r["b0_keys"]),
                      "share_25db": CC.share_at(r["psnr"], 25.0)})
        if not oracle_done and r.get("oracle_psnr") and r.get("oracle_keys") is not None:
            curve.append({"arm": ORACLE, "margin": 0.0, "label": ORACLE_LABEL,
                          "run": r["name"], **CC.arm_summary(r["oracle_psnr"], r["oracle_keys"], r["b0_keys"]),
                          "share_25db": CC.share_at(r["oracle_psnr"], 25.0)})
            oracle_done = True
    arms = list(ctx.p["arms"]) + [GRID_ORACLE] + ([ORACLE] if oracle_done else [])
    matched: List[Dict[str, Any]] = []
    for lv in CFG["quality_levels"]:
        best = CC.matched_quality(curve, arms, float(lv["psnr_db"]), float(lv["share"]))
        diffs: Dict[str, Optional[float]] = {
            "convolutional head minus 185 scalar network (points)": CC.points_minus(best, CONV, "network_scalar"),
            "convolutional head minus 185 grid network (points)": CC.points_minus(best, CONV, "network_grid"),
            "convolutional head minus pose table (points)": CC.points_minus(best, CONV, REF_ARM),
        }
        matched.append({"name": lv["name"], "psnr_db": float(lv["psnr_db"]), "share": float(lv["share"]),
                        "best": best, "diffs": diffs})

    for c in curve:
        tag = c["run"]
        ctx.metrics[f"removal_pct_{tag}"] = float(c["removal_pct"])
        ctx.metrics[f"share_40db_{tag}"] = float(c["share_40db"])
        ctx.metrics[f"share_35db_{tag}"] = float(c["share_35db"])
        ctx.metrics[f"share_30db_{tag}"] = float(c["share_30db"])
    for m in matched:
        for arm, b in m["best"].items():
            if b is not None:
                ctx.metrics[f"matched_{m['name']}_{arm}_removal_pct"] = float(b["removal_pct"])

    elapsed = {k: float(v) for k, v in ctx.out.items() if k.startswith("elapsed_")}
    reports = ctx.root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    curve_path = reports / "curve.csv"
    with curve_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["arm", "margin_or_k", "margin_source", "evaluator_run", "tile_keys", "removal_pct", "share_40db",
                    "share_35db", "share_30db", "worst_psnr_db", "mean_psnr_db", "median_psnr_db", "views_at_cap"])
        for c in curve:
            w.writerow([c["arm"], f"{c['margin']:.9g}", c["label"], c["run"], f"{c['tile_keys']:.0f}",
                        f"{c['removal_pct']:.4f}", f"{c['share_40db']:.4f}", f"{c['share_35db']:.4f}",
                        f"{c['share_30db']:.4f}", f"{c['worst_psnr_db']:.4f}", f"{c['mean_psnr_db']:.4f}",
                        f"{c['median_psnr_db']:.4f}", f"{int(c['views_at_cap'])}"])
    report = reports / "summary.md"
    report.write_text(render(ctx, result, gate_rows, results, curve, matched, ctx.out["record"],
                             ctx.out["pred_check"], n_expected, ctx.out["breakdown"], elapsed), encoding="utf-8")
    print(f"  validity: {result.verdict} ({result.passed}/{result.total} evaluator runs)", flush=True)
    print(f"  {ctx.out['breakdown']['gpu_note']}", flush=True)
    if ctx.mode == "quick":
        raise Incomplete("quick run: two multipliers and two arms on the quick dataset, wiring only, never a verdict")
    return ctx.decide_gate(result, report="reports/summary.md", note=DECLARED)


# -- wiring -------------------------------------------------------------------------------------------

PARAMS = Params(
    full=dict(k=list(CFG["k_multipliers"]), margins=list(CFG["margins"]), arms=list(CFG["arms"]),
              deeper=list(CFG["deeper_cuts"]), include_own=True, seeds=list(CFG["seeds"]), epochs=int(CFG["conv"]["epochs"])),
    quick=dict(k=list(CFG["quick_k_multipliers"]), margins=list(CFG["quick_margins"]), arms=list(CFG["quick_arms"]),
               deeper=list(CFG["quick_deeper_cuts"]), include_own=False, seeds=list(CFG["quick_seeds"]), epochs=int(CFG["conv"]["quick_epochs"])),
    common=dict(splats=int(CFG["splats"]), res=int(CFG["res"]), warmup=int(CFG["warmup"])),
)
STAGES = [
    _stage("source", body_source, "idea 185's files and modules present and pinned; its record; test and selection views"),
    _stage("train", body_train, "convolutional head, CUDA only (refuses the CPU; the flow ends INCOMPLETE without CUDA)"),
    _stage("export", body_export, "ONNX export and parity; one prediction CSV per multiplier k and per 185 arm and margin"),
    _stage("eval", body_eval, "nosp_splat_datagen --eval on each CSV, each run killed at its limit"),
    _stage("breakdown", body_breakdown,
           "measured time per view by part: feature build, network on CPU and GPU (batch 1 and batched), pose table"),
    _stage("summary", body_summary, "validity gate, curve.csv, the matched-quality read, reports/summary.md"),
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
        print(f"FULL RUN: training on the CUDA GPU only (refuses without CUDA), then about 40 evaluator runs of "
              f"{CFG['test_views']} views "
              "(about 45 s each), then the GPU timing. Long; stages resume.", flush=True)
        for name, rec in CFG["stages"].items():
            print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                  f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
