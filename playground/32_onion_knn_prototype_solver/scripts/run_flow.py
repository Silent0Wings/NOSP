"""
Idea 32 -- onion kNN prototype solver, declared on the shared pipeline engine
(plan_onion_knn_prototype_solver.md; interface spec: .ignore/implementation/idea32_interfaces.md).

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

Stages (the engine numbers the output folders 01_dataset .. 06_gate):
  dataset      full: 3 multi-shell bunny datasets (shells 0.4,1,4; seeds 1337, 2027, 4242) and
               their split.csv per split. quick: the cached single-radius v1000 (seed 1337).
               The dataset and split logic is the one idea 29 uses (same cache, same seeds).
  condense     nosp_knn_prototype condense for every k in k_values and every order seed
               (full: 5 order seeds; quick: 1). Reported: reduction, unremovable, invariant.
  calibrate    nosp_knn_prototype signals --fold calib at the gate k, then calibrate_hit.py
               (thresholds.json, precision / hit-rate curve).
  heldout_cpp  nosp_knn_prototype heldout: live re-measurement of every test view on the
               real mesh, arms knn_proto / nearest_proto / constant.
  paths        radius map (nosp_validity_heatmap, when it is built) and nosp_knn_prototype
               paths per unit. Without the radius map the radius_map baseline is missing.
  gate         the ONE deciding stage: GATE_SPEC over every seed x split. A missing radius_map
               baseline is INCOMPLETE (exit 3), never a PASS or FAIL.

The gate numbers are constants here (declared before the first full run; configs/gate.yaml
mirrors them for review and does not drive the flow). The gate is pending owner confirmation.
"""
from __future__ import annotations

import csv
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
SHARED = PLAYGROUND / "_shared"
SCRIPTS = IDEA / "scripts"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402  (also puts tools/training on sys.path)
import nosp_schema  # noqa: E402  (tools/training)
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

CALIBRATE = SCRIPTS / "calibrate_hit.py"
EXE_KNN = "nosp_knn_prototype.exe"
EXE_HEATMAP = "nosp_validity_heatmap.exe"
OWNER_KNN = ("onion-knn-prototype-solver (plan_onion_knn_prototype_solver.md, Stage 2 Item 1: "
             "nosp_knn_prototype)")
OWNER_HEATMAP = "plane-validity-radius-heatmap (nosp_validity_heatmap)"
EVIDENCE_DIR = fc.REPO / ".ignore" / "benchmark_results" / "onion_knn_prototype_solver"

SPLITS = ("interleaved", "cap_holdout")
TRAIN_FRAC, CALIB_FRAC, HOLDOUT_FRAC = 0.70, 0.15, 0.15
MULTI_SHELLS = "0.4,1,4"
FIXED_SEED = 1337  # quick dataset seed (cached single-radius v1000)
FIXED_CACHE = S.CACHE / "bunny_v1000_r64_seed1337_fixed.nospds"
PATHS = "slow_orbit,fly_through,subpixel_jitter,fast_flick"
PATH_ARMS = ("every_frame", "knn_proto", "constant", "radius_map")  # report order
HELDOUT_ARMS = ("knn_proto", "nearest_proto", "constant")          # report order
K_GATE = 5      # the k the hit rule is calibrated and gated at
ORDER_GATE = 0  # the order seed whose condensed set is the solver under test

CONDENSE_COLUMNS = ("unit", "k", "order_seed", "n_train", "n_kept", "reduction_ratio",
                    "n_unremovable", "n_unserved", "passes", "invariant_ok",
                    "distinct_winners_train", "distinct_bins_kept", "seconds")

GATE = ("for every seed x split of the multi-shell dataset, the condensed kNN prototype solver "
        "satisfies the lossless invariant on all training anchors, its hits keep rho >= 0.97 on "
        ">= 97 % of non-flat held-out views with a non-flat hit rate >= 35 %, and on the scripted "
        "paths it skips >= 10 pp more inferences than the radius-map gate at equal or better % "
        "frames with rho >= 0.97")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("precision_nonflat", ">=", 0.97),
              Criterion("hit_rate_nonflat", ">=", 0.35),
              Criterion("invariant_ok", ">=", 1.0),
              Criterion("path_skip_gain_pp", ">=", 10.0),
              Criterion("path_pct_pass_ok", ">=", 1.0)),
    quantifier_phrase="for every seed x split",
    min_units=6,
    baseline="radius-map gate (path skip rate and % frames) and constant plane bin",
    model_scored=False,
)

PARAMS = Params(
    common=dict(views=1000, rays=64, shells=MULTI_SHELLS, k_gate=K_GATE, precision=0.97,
                confidence=0.95, eps_flat=0.005, retention=0.97, path_hz=60, path_seed=1337,
                paths=PATHS),
    full=dict(seeds=[1337, 2027, 4242], k_values=[3, 5, 8], order_seeds=[0, 1, 2, 3, 4],
              heatmap_anchors=64, heatmap_rays=32, path_rays=32, path_duration=10),
    quick=dict(seeds=[FIXED_SEED], k_values=[K_GATE], order_seeds=[0],
               heatmap_anchors=4, heatmap_rays=16, path_rays=16, path_duration=1),
)


# -- split helpers (copied from idea 29: the same interleaved / cap_holdout definitions) ---

def split_interleaved(n: int, seed: int) -> np.ndarray:
    """Seeded random permutation: 70 % train, 15 % calib, 15 % test."""
    rng = np.random.default_rng(seed)
    perm = rng.permutation(n)
    n_train = int(round(TRAIN_FRAC * n))
    n_calib = int(round(CALIB_FRAC * n))
    fold = np.full(n, "test", dtype="<U5")
    fold[perm[:n_train]] = "train"
    fold[perm[n_train:n_train + n_calib]] = "calib"
    return fold


def split_cap_holdout(positions: np.ndarray, center: np.ndarray, seed: int) -> np.ndarray:
    """Cap holdout along a seeded random axis a.

    u = normalize(position - AABB centre). test = the 15 % with the largest u.a;
    calib = the 15 % (of the rest) with the largest u.(-a); everything else is train."""
    rng = np.random.default_rng(seed)
    axis = rng.normal(size=3)
    axis = axis / np.linalg.norm(axis)
    u = positions - center
    norms = np.linalg.norm(u, axis=1)
    norms[norms == 0.0] = 1.0
    u = u / norms[:, None]
    s = u @ axis
    n = int(s.shape[0])
    m = int(round(HOLDOUT_FRAC * n))
    fold = np.full(n, "train", dtype="<U5")
    test_idx = np.argsort(-s, kind="stable")[:m]
    fold[test_idx] = "test"
    remaining = np.setdiff1d(np.arange(n), test_idx)
    by_neg_axis = remaining[np.argsort(s[remaining], kind="stable")]  # largest u.(-a) first
    fold[by_neg_axis[:m]] = "calib"
    return fold


# -- small readers and writers -----------------------------------------------------------

def _read_rows(path: Any) -> List[Dict[str, Any]]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        rows = []
        for raw in csv.DictReader(f):
            row: Dict[str, Any] = {}
            for key, value in raw.items():
                try:
                    row[key] = float(value)
                except (TypeError, ValueError):
                    row[key] = value
            rows.append(row)
    return rows


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return int(value)
    return value


def _write_csv(path: Path, columns: tuple, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for r in rows:
            w.writerow([_cell(r.get(c)) for c in columns])


def _write_split_csv(path: Path, fold: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "fold"])
        for i, label in enumerate(fold):
            w.writerow([i, str(label)])


def _json_load(path: Any) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _req(doc: Dict[str, Any], key: str) -> Any:
    if key not in doc:
        raise fc.StepFailed(f"condense report lacks key {key!r}")
    return doc[key]


def _num(value: Any) -> Optional[float]:
    """JSON-safe number: missing, NaN and inf become None (a gate criterion fails on None)."""
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _fmt(value: Any, digits: int = 4) -> str:
    v = _num(value)
    return "n/a" if v is None else f"{v:.{digits}f}"


def _md_table(headers: List[str], rows: List[List[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines


def _dataset_path(views: int, rays: int, seed: int) -> Path:
    return S.CACHE / f"bunny_v{views}_r{rays}_seed{seed}_shells{MULTI_SHELLS.replace(',', '-')}.nospds"


def _units_for_dataset(path: Path, seed: int, stage_dir: Path) -> List[Dict[str, Any]]:
    """One unit per split of one dataset: split.csv written under the stage folder."""
    header, records = nosp_schema.load_nosp_dataset(path)
    prov = nosp_schema.load_provenance(path, header)
    n = len(records)
    positions = np.stack([np.asarray(records["pose"]["posX"], dtype=np.float64),
                          np.asarray(records["pose"]["posY"], dtype=np.float64),
                          np.asarray(records["pose"]["posZ"], dtype=np.float64)], axis=1)
    center = np.array([(prov["aabb_min_x"] + prov["aabb_max_x"]) / 2.0,
                       (prov["aabb_min_y"] + prov["aabb_max_y"]) / 2.0,
                       (prov["aabb_min_z"] + prov["aabb_max_z"]) / 2.0])
    units = []
    for split in SPLITS:
        if split == "interleaved":
            fold = split_interleaved(n, seed)
        else:
            fold = split_cap_holdout(positions, center, seed)
        unit = f"seed{seed}_{split}"
        csv_path = stage_dir / unit / "split.csv"
        _write_split_csv(csv_path, fold)
        counts = {lab: int(np.count_nonzero(fold == lab)) for lab in ("train", "calib", "test")}
        units.append({"unit": unit, "seed": seed, "split": split, "dataset": str(path),
                      "split_csv": str(csv_path), "n": n, "counts": counts})
    return units


# -- stages ------------------------------------------------------------------------------

def dataset_stage(name: str = "dataset") -> Stage:
    def fn(ctx: Context):
        # Fail early (rule 8) before any generation when the C++ tool is not built.
        S.require_binary(EXE_KNN, OWNER_KNN)
        p = ctx.p
        if ctx.dataset_override is not None:
            if ctx.mode == "full":
                raise Incomplete("full mode needs the 3 multi-shell seed datasets; --dataset is a "
                                 "quick/dev override")
            paths = [fc.ensure_dataset(FIXED_CACHE, views=p["views"], radius_scales=None,
                                       rays=p["rays"], seed=FIXED_SEED, existing=ctx.dataset_override,
                                       log_dir=ctx.stage_dir)]
        elif ctx.mode == "quick":
            paths = [fc.ensure_dataset(FIXED_CACHE, views=p["views"], radius_scales=None,
                                       rays=p["rays"], seed=FIXED_SEED, log_dir=ctx.stage_dir)]
        else:
            paths = []
            for seed in p["seeds"]:
                log_dir = ctx.stage_dir / f"seed{seed}"
                log_dir.mkdir(parents=True, exist_ok=True)
                paths.append(fc.ensure_dataset(_dataset_path(p["views"], p["rays"], seed),
                                               views=p["views"], radius_scales=MULTI_SHELLS,
                                               rays=p["rays"], seed=seed, log_dir=log_dir))
        units: List[Dict[str, Any]] = []
        for path in paths:
            prov = nosp_schema.load_provenance(path)
            units += _units_for_dataset(path, int(prov["seed"]), ctx.stage_dir)
        return {"dataset": str(paths[0]), "units": units}
    return Stage(name, fn, "3 multi-shell datasets + interleaved / cap_holdout splits (full) / "
                           "cached v1000 fixed (quick)")


def condense_stage(name: str = "condense") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(EXE_KNN, OWNER_KNN)
        p = ctx.p
        rows: List[Dict[str, Any]] = []
        models: Dict[str, Dict[str, Dict[str, str]]] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            for k in p["k_values"]:
                for seed in p["order_seeds"]:
                    cdir = ctx.stage_dir / unit / f"k{k}_o{seed}"
                    cdir.mkdir(parents=True, exist_ok=True)
                    model = cdir / "model.nospknn"
                    report = cdir / "condense.json"
                    protos = cdir / "prototypes.csv"
                    fc.run([exe, "condense", "--dataset", u["dataset"], "--split", u["split_csv"],
                            "--k", k, "--eps-flat", p["eps_flat"], "--retention", p["retention"],
                            "--order-seed", seed, "--out", model, "--report", report,
                            "--prototypes-csv", protos], log=cdir / "condense.log")
                    doc = _json_load(report)
                    rows.append({
                        "unit": unit, "k": int(k), "order_seed": int(seed),
                        "n_train": _req(doc, "n_train"), "n_kept": _req(doc, "n_kept"),
                        "reduction_ratio": _req(doc, "reduction_ratio"),
                        "n_unremovable": _req(doc, "n_unremovable"),
                        "n_unserved": _req(doc, "n_unserved"), "passes": _req(doc, "passes"),
                        "invariant_ok": bool(_req(doc, "invariant_ok")),
                        "distinct_winners_train": _req(doc, "distinct_winners_train"),
                        "distinct_bins_kept": _req(doc, "distinct_bins_kept"),
                        "seconds": _req(doc, "seconds"),
                    })
                    models.setdefault(unit, {}).setdefault(str(k), {})[str(seed)] = str(model)
        summary = ctx.stage_dir / "condense_summary.csv"
        _write_csv(summary, CONDENSE_COLUMNS, rows)
        return {"condense_rows": rows, "models": models, "condense_summary": str(summary)}
    return Stage(name, fn, "nosp_knn_prototype condense per k and order seed (reduction, invariant)")


def _gate_model(ctx: Context, unit: str) -> str:
    return ctx.out["models"][unit][str(K_GATE)][str(ORDER_GATE)]


def calibrate_stage(name: str = "calibrate") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(EXE_KNN, OWNER_KNN)
        p = ctx.p
        if K_GATE not in p["k_values"] or ORDER_GATE not in p["order_seeds"]:
            raise fc.StepFailed(f"k_values {p['k_values']} must contain the gate k = {K_GATE} and "
                                f"order_seeds {p['order_seeds']} must contain {ORDER_GATE}")
        thresholds: Dict[str, str] = {}
        curves: Dict[str, str] = {}
        calib_stats: Dict[str, str] = {}
        signals: Dict[str, str] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            udir = ctx.stage_dir / unit
            udir.mkdir(parents=True, exist_ok=True)
            sig = udir / "signals_calib.csv"
            fc.run([exe, "signals", "--model", _gate_model(ctx, unit), "--dataset", u["dataset"],
                    "--split", u["split_csv"], "--fold", "calib", "--out", sig],
                   log=udir / "signals_calib.log")
            thr = udir / "thresholds.json"
            curve_csv = udir / "curve.csv"
            stats = udir / "calibrate_stats.json"
            fc.run([fc.PY, CALIBRATE, "--signals", sig, "--k", K_GATE, "--out", thr,
                    "--target", p["precision"], "--confidence", p["confidence"],
                    "--eps-flat", p["eps_flat"], "--retention", p["retention"],
                    "--curve-out", curve_csv, "--stats-out", stats],
                   log=udir / "calibrate.log")
            thresholds[unit] = str(thr)
            curves[unit] = str(curve_csv)
            calib_stats[unit] = str(stats)
            signals[unit] = str(sig)
        return {"thresholds": thresholds, "curves": curves, "calib_stats": calib_stats,
                "signals_calib": signals}
    return Stage(name, fn, "nosp_knn_prototype signals (calib) + calibrate_hit.py at the gate k")


def heldout_stage(name: str = "heldout_cpp") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(EXE_KNN, OWNER_KNN)
        heldout: Dict[str, str] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            udir = ctx.stage_dir / unit
            hdir = udir / "heldout"
            hdir.mkdir(parents=True, exist_ok=True)
            fc.run([exe, "heldout", "--model", _gate_model(ctx, unit), "--dataset", u["dataset"],
                    "--split", u["split_csv"], "--thresholds", ctx.out["thresholds"][unit],
                    "--out", hdir], log=udir / "heldout.log")
            heldout[unit] = str(hdir / "heldout_summary.csv")
        return {"heldout": heldout}
    return Stage(name, fn, "nosp_knn_prototype heldout (live re-measurement, every arm)")


def paths_stage(name: str = "paths") -> Stage:
    def fn(ctx: Context):
        knn = S.require_binary(EXE_KNN, OWNER_KNN)
        p = ctx.p
        first = ctx.out["units"][0]
        rmap: Optional[Path] = None
        heat = fc.BIN / EXE_HEATMAP
        if heat.is_file():
            # The radius map is built on the dataset's own mesh (absolute path from provenance).
            mdir = ctx.stage_dir / "radius_map"
            mdir.mkdir(parents=True, exist_ok=True)
            mesh_path = nosp_schema.load_provenance(first["dataset"])["mesh_path"]
            fc.run([heat, "--out", mdir, "--mesh", mesh_path, "--anchors", p["heatmap_anchors"],
                    "--rays", p["heatmap_rays"]], log=ctx.stage_dir / "heatmap.log")
            candidate = mdir / "map.nospvrm"
            if not candidate.is_file():
                raise fc.StepFailed(f"nosp_validity_heatmap wrote no {candidate}")
            rmap = candidate
        summaries: Dict[str, str] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            udir = ctx.stage_dir / unit
            pdir = udir / "paths"
            pdir.mkdir(parents=True, exist_ok=True)
            args: List[Any] = [knn, "paths", "--model", _gate_model(ctx, unit), "--dataset",
                               u["dataset"], "--split", u["split_csv"], "--thresholds",
                               ctx.out["thresholds"][unit], "--paths", p["paths"], "--hz",
                               p["path_hz"], "--duration", p["path_duration"], "--rays",
                               p["path_rays"], "--seed", p["path_seed"], "--out", pdir]
            if rmap is not None:
                args += ["--radius-map", rmap]
            fc.run(args, log=udir / "paths.log")
            summaries[unit] = str(pdir / "summary.csv")
        return {"paths": summaries, "radius_map": str(rmap) if rmap is not None else None,
                "radius_map_missing": rmap is None}
    return Stage(name, fn, "radius map (when built) + nosp_knn_prototype paths per unit (reported)")


def _path_gate(path_rows: List[Dict[str, Any]]) -> tuple:
    """(min over paths of knn_proto - radius_map skip rate, in pp; every path keeps % frames
    rho >= 0.97 at least as high as the radius map). Both None when no path is measured."""
    by_path: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for r in path_rows:
        by_path.setdefault(str(r["path"]), {})[str(r["arm"])] = r
    gains: List[float] = []
    pct_ok = True
    for path_name, arms in by_path.items():
        if "knn_proto" not in arms or "radius_map" not in arms:
            raise fc.StepFailed(f"path {path_name}: summary lacks the knn_proto or radius_map row")
        knn, rad = arms["knn_proto"], arms["radius_map"]
        gains.append(100.0 * (float(knn["skip_rate"]) - float(rad["skip_rate"])))
        if not float(knn["pct_frames_pass"]) >= float(rad["pct_frames_pass"]):
            pct_ok = False
    if not gains:
        return None, False
    return min(gains), pct_ok


def _report(ctx: Context, rows: List[Dict[str, Any]], verdict_line: str, expected: int,
            condense_rows: List[Dict[str, Any]], heldout: Dict[str, Dict[str, Dict[str, Any]]],
            curves: Dict[str, str], path_tables: Dict[str, List[Dict[str, Any]]]) -> Path:
    p = ctx.p
    lines: List[str] = [
        f"# {IDEA.name} -- onion kNN prototype solver summary ({ctx.mode} run)", "",
        f"**Gate (declared):** {GATE}", "",
        f"**Verdict: {verdict_line}**", "",
        "Status: declared, flow written, NOT RUN; gate pending owner confirmation.", ""]
    if ctx.mode == "quick":
        lines += ["Quick mode: wiring only, never a verdict (PLAYGROUND_RULES rule 5).", ""]

    lines += ["## Gate table (knn_proto arm, per seed x split)", ""]
    gate_rows = []
    for r in rows:
        gate_rows.append([r["unit"], _fmt(r["precision_nonflat"]), _fmt(r["hit_rate_nonflat"]),
                          "yes" if r["invariant_ok"] else "no", _fmt(r["path_skip_gain_pp"], 2),
                          "yes" if r["path_pct_pass_ok"] else "no",
                          "yes" if GATE_SPEC.unit_passes(r) else "no"])
    lines += _md_table(["unit", "precision_nonflat", "hit_rate_nonflat", "invariant_ok (gate k, all order seeds)",
                        "path skip gain pp (min over paths)", "path % frames >= radius map",
                        "passes gate"], gate_rows) + [""]

    lines += ["## Reduction ratio and unremovable prototypes (condense, min..max over order seeds)", ""]
    red_rows = []
    for unit in [r["unit"] for r in rows]:
        for k in sorted({int(r["k"]) for r in condense_rows}):
            cells = [r for r in condense_rows if r["unit"] == unit and int(r["k"]) == k]
            if not cells:
                continue
            red = [float(c["reduction_ratio"]) for c in cells]
            kept = [int(c["n_kept"]) for c in cells]
            unrem = [int(c["n_unremovable"]) for c in cells]
            unserved = [int(c["n_unserved"]) for c in cells]
            red_rows.append([unit, k, len(cells), int(cells[0]["n_train"]),
                             f"{min(kept)}..{max(kept)}", f"{min(red):.4f}..{max(red):.4f}",
                             f"{min(unrem)}..{max(unrem)}", f"{min(unserved)}..{max(unserved)}",
                             "yes" if all(c["invariant_ok"] for c in cells) else "no"])
    lines += _md_table(["unit", "k", "order seeds", "n_train", "n_kept", "reduction ratio",
                        "unremovable", "unserved", "invariant_ok (all seeds)"], red_rows) + [""]

    lines += ["## Held-out live arms (test fold, every arm; reported)", ""]
    ho_rows = []
    for unit, arms in heldout.items():
        for arm in HELDOUT_ARMS:
            a = arms.get(arm)
            if a is None:
                continue
            ho_rows.append([unit, arm, int(a["n_test"]), int(a["n_nonflat"]), int(a["hits"]),
                            int(a["hits_nonflat"]), _fmt(a["precision_nonflat"]),
                            _fmt(a["hit_rate_nonflat"]), int(a["parity_mismatches"])])
    lines += _md_table(["unit", "arm", "n_test", "n_nonflat", "hits", "hits (non-flat)",
                        "precision (non-flat)", "hit rate (non-flat)", "parity mismatches"],
                       ho_rows) + [""]

    lines += ["## Precision-hit-rate curve (calibration fold, gate k; reported)", ""]
    curve_rows = []
    for unit, path in curves.items():
        for r in _read_rows(path):
            curve_rows.append([unit, _fmt(r["target"], 2),
                               "yes" if float(r["feasible"]) == 1.0 else "no",
                               _fmt(r["agree_min"], 4), _fmt(r["margin_min"], 2), _fmt(r["dist_max"], 4),
                               _fmt(r["calib_precision_nonflat"]), _fmt(r["calib_cp_lower"]),
                               _fmt(r["calib_hit_rate_nonflat"])])
    lines += _md_table(["unit", "target precision", "feasible", "agree_min", "margin_min", "dist_max",
                        "calib precision", "calib CP lower", "calib hit rate (non-flat)"],
                       curve_rows) + [""]

    lines += ["## Path replay (per seed x split; reported, gated through path skip gain and % frames)", ""]
    path_out: List[List[Any]] = []
    for unit, prow in path_tables.items():
        arm_rank = {arm: i for i, arm in enumerate(PATH_ARMS)}
        for r in sorted(prow, key=lambda r: (str(r["path"]), arm_rank.get(str(r["arm"]), len(PATH_ARMS)))):
            path_out.append([unit, r["path"], r["arm"], int(r["frames"]), _fmt(r["skip_rate"]),
                             _fmt(r["mean_rho_nonflat"]), _fmt(r["min_rho_nonflat"]),
                             _fmt(r["pct_frames_pass"], 2)])
    if path_out:
        lines += _md_table(["unit", "path", "arm", "frames", "skip rate", "mean rho (non-flat)",
                            "min rho (non-flat)", "% frames rho >= 0.97"], path_out)
    else:
        lines.append("(no path rows: the radius_map baseline or the path replay is missing)")
    lines += ["", f"Units: {len(rows)} (expected {expected}). Configuration: k_values "
                  f"{p['k_values']}, order_seeds {p['order_seeds']}, gate k {K_GATE}, order seed "
                  f"{ORDER_GATE}, precision {p['precision']}, confidence {p['confidence']}.", ""]
    report_path = ctx.stage_dir / "reports" / "knn_prototype_summary.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def gate_stage(name: str = "gate") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        expected = len(p["seeds"]) * len(SPLITS)
        order_seeds = [int(s) for s in p["order_seeds"]]
        radius_missing = bool(ctx.out["radius_map_missing"])
        rows: List[Dict[str, Any]] = []
        heldout: Dict[str, Dict[str, Dict[str, Any]]] = {}
        path_tables: Dict[str, List[Dict[str, Any]]] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            arms = {str(r["arm"]): r for r in _read_rows(ctx.out["heldout"][unit])}
            if "knn_proto" not in arms:
                raise fc.StepFailed(f"{unit}: heldout_summary.csv lacks the knn_proto row")
            heldout[unit] = arms
            knn = arms["knn_proto"]
            inv = [r for r in ctx.out["condense_rows"] if r["unit"] == unit and int(r["k"]) == K_GATE]
            invariant_ok = (len(inv) == len(order_seeds)
                            and all(bool(r["invariant_ok"]) for r in inv))
            path_tables[unit] = _read_rows(ctx.out["paths"][unit])
            gain, pct_ok = (None, False) if radius_missing else _path_gate(path_tables[unit])
            rows.append({"unit": unit,
                         "precision_nonflat": _num(knn["precision_nonflat"]),
                         "hit_rate_nonflat": _num(knn["hit_rate_nonflat"]),
                         "invariant_ok": invariant_ok,
                         "path_skip_gain_pp": _num(gain),
                         "path_pct_pass_ok": bool(pct_ok)})

        if radius_missing:
            verdict_line = ("INCOMPLETE -- the radius_map baseline is missing (nosp_validity_heatmap.exe "
                            "is not built); the path criterion cannot be measured")
            _report(ctx, rows, verdict_line, expected, ctx.out["condense_rows"], heldout,
                    ctx.out["curves"], path_tables)
            raise Incomplete("the radius-map baseline is missing: nosp_validity_heatmap.exe is not built "
                             "(owner: plane-validity-radius-heatmap); the path criterion needs the "
                             "radius_map arm (plan Stage 0)")

        result = GATE_SPEC.evaluate(rows, expected=expected)
        verdict_line = f"{result.verdict} -- {result.passed}/{result.total} units pass (expected {expected} units)"
        report_path = _report(ctx, rows, verdict_line, expected, ctx.out["condense_rows"], heldout,
                              ctx.out["curves"], path_tables)

        if ctx.mode == "full":
            # Evidence copy (rule 9 evidence location of the plan). Quick runs never publish.
            EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(report_path, EVIDENCE_DIR / "knn_prototype_summary.md")
            _write_csv(EVIDENCE_DIR / "condense_summary.csv", CONDENSE_COLUMNS, ctx.out["condense_rows"])
            for unit in [r["unit"] for r in rows]:
                shutil.copy2(ctx.out["curves"][unit], EVIDENCE_DIR / f"{unit}_curve.csv")
                shutil.copy2(ctx.out["heldout"][unit], EVIDENCE_DIR / f"{unit}_heldout_summary.csv")
                shutil.copy2(ctx.out["paths"][unit], EVIDENCE_DIR / f"{unit}_paths_summary.csv")

        precisions = [r["precision_nonflat"] for r in rows if r["precision_nonflat"] is not None]
        hits = [r["hit_rate_nonflat"] for r in rows if r["hit_rate_nonflat"] is not None]
        gains = [r["path_skip_gain_pp"] for r in rows if r["path_skip_gain_pp"] is not None]
        reductions = [float(r["reduction_ratio"]) for r in ctx.out["condense_rows"] if int(r["k"]) == K_GATE]
        if precisions:
            ctx.metrics["min_precision_nonflat"] = min(precisions)
        if hits:
            ctx.metrics["min_hit_rate_nonflat"] = min(hits)
        if gains:
            ctx.metrics["min_path_skip_gain_pp"] = min(gains)
        if reductions:
            ctx.metrics["mean_reduction_ratio_gate_k"] = sum(reductions) / len(reductions)
        ctx.metrics["units_measured"] = float(len(rows))
        parity = sum(int(float(arms["knn_proto"]["parity_mismatches"])) for arms in heldout.values())
        ctx.metrics["parity_mismatches_knn_proto"] = float(parity)

        decision = ctx.decide_gate(result, report=report_path.relative_to(ctx.root).as_posix(),
                                   note=f"gate rows: {len(rows)}; parity mismatches (knn_proto): {parity}")
        return {"gate_rows": rows, **decision}
    return Stage(name, fn, "PASS/FAIL on the knn_proto gate over every seed x split (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=PARAMS,
    stages=[dataset_stage(), condense_stage(), calibrate_stage(), heldout_stage(),
            paths_stage(), gate_stage()],
)

if __name__ == "__main__":
    PIPE.main()
