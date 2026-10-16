"""
Idea 29 -- kNN confidence gate, declared on the shared pipeline engine
(plan_knn_confidence_gate.md; interface spec: nosp_knn_confidence + fit_gate.py).

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

Stages (the engine numbers the output folders 01_dataset .. 07_gate):
  dataset      full: 3 multi-shell bunny datasets (shells 0.4,1,4; seeds 1337, 2027, 4242).
               quick: the cached single-radius v1000 dataset (seed 1337). --dataset overrides.
  split        per dataset: interleaved and cap_holdout split.csv (train / calib / test)
  signals      nosp_knn_confidence signals, calib and test, for every k in k_values
  calibrate    fit_gate.py fit: thresholds.json at k_gate (the gate) and a sweep per k;
               fit_gate.py conformal-check (reported, not gated)
  heldout_cpp  nosp_knn_confidence heldout: live re-measurement on the real mesh
  paths        radius map (nosp_validity_heatmap) + nosp_knn_confidence paths (reported, not gated)
  gate         the ONE deciding stage: GATE_SPEC over every seed x split (heldout_summary.csv)

The gate numbers are constants here (declared before the first full run; the
configs/gate.yaml file mirrors them for review and does not drive the flow).
"""
from __future__ import annotations

import csv
import json
import math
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

FIT_GATE = SCRIPTS / "fit_gate.py"
EXE_KNN = "nosp_knn_confidence.exe"
EXE_HEATMAP = "nosp_validity_heatmap.exe"
OWNER_KNN = "knn-confidence-gate (plan_knn_confidence_gate.md, Stage 2 Item 2: nosp_knn_confidence)"
OWNER_HEATMAP = "plane-validity-radius-heatmap (nosp_validity_heatmap)"

SPLITS = ("interleaved", "cap_holdout")
TRAIN_FRAC, CALIB_FRAC, HOLDOUT_FRAC = 0.70, 0.15, 0.15
MULTI_SHELLS = "0.4,1,4"
FIXED_SEED = 1337  # quick dataset seed (cached single-radius v1000)
FIXED_CACHE = S.CACHE / "bunny_v1000_r64_seed1337_fixed.nospds"
PATHS = "slow_orbit,fly_through,subpixel_jitter,fast_flick"
PATH_ARMS = ("every_frame", "g1_lookup", "g2_hold", "distance_only", "radius_map")  # table order
ALL_ARMS = ("g1", "distance_only", "agree_only", "margin_only", "agree_margin", "agree_dist",
            "margin_dist")
ARM_SIGNALS = {"g1": "agree + margin + dist", "distance_only": "dist",
               "agree_only": "agree", "margin_only": "margin", "agree_margin": "agree + margin",
               "agree_dist": "agree + dist", "margin_dist": "margin + dist"}
K_GATE = 5

GATE = ("for every seed x split of the multi-shell dataset, the calibrated G1 gate keeps rho >= 0.97 "
        "on >= 97 % of accepted non-flat test poses with non-flat coverage >= 35 %, and its coverage "
        "is >= 10 pp above the distance-only gate calibrated to the same precision")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("precision_nonflat", ">=", 0.97),
              Criterion("coverage_nonflat", ">=", 0.35),
              Criterion("coverage_gain_pp", ">=", 10.0)),
    quantifier_phrase="for every seed x split",
    min_units=6,
    baseline="distance-only kNN gate calibrated to the same precision",
    model_scored=False,
)

PARAMS = Params(
    common=dict(views=1000, rays=64, shells=MULTI_SHELLS, k_gate=K_GATE, precision=0.97,
                confidence=0.95, eps_flat=0.005, retention=0.97, path_hz=60, path_seed=1337,
                paths=PATHS),
    full=dict(seeds=[1337, 2027, 4242], k_values=[3, 5, 8], conformal_resplits=200,
              heatmap_anchors=64, heatmap_rays=32, path_rays=32, path_duration=10),
    quick=dict(seeds=[FIXED_SEED], k_values=[K_GATE], conformal_resplits=50,
               heatmap_anchors=4, heatmap_rays=16, path_rays=16, path_duration=1),
)


# -- split helpers (rule 9: random draws live only in functions named split*) ------------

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


def _write_split_csv(path: Path, fold: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "fold"])
        for i, label in enumerate(fold):
            w.writerow([i, str(label)])


# -- small readers -----------------------------------------------------------------------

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


def _num(value: Any) -> Optional[float]:
    """JSON-safe number: NaN / inf become None (the gate treats a missing value as a failure)."""
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _fmt(value: Any, digits: int = 4) -> str:
    v = _num(value)
    return "n/a" if v is None else f"{v:.{digits}f}"


def _md_table(headers: List[str], rows: List[List[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines


def _dataset_path(views: int, rays: int, seed: int) -> Path:
    return S.CACHE / f"bunny_v{views}_r{rays}_seed{seed}_shells{MULTI_SHELLS.replace(',', '-')}.nospds"


# -- stages ------------------------------------------------------------------------------

def dataset_stage(name: str = "dataset") -> Stage:
    def fn(ctx: Context):
        # Fail early (rule 8) before any generation when a C++ tool is not built.
        S.require_binary(EXE_KNN, OWNER_KNN)
        S.require_binary(EXE_HEATMAP, OWNER_HEATMAP)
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
        datasets = []
        for path in paths:
            prov = nosp_schema.load_provenance(path)
            datasets.append({"seed": int(prov["seed"]), "path": str(path)})
        return {"dataset": str(paths[0]), "datasets": datasets}
    return Stage(name, fn, "3 multi-shell datasets (full) / cached v1000 fixed (quick)")


def split_stage(name: str = "split") -> Stage:
    def fn(ctx: Context):
        units = []
        for ds in ctx.out["datasets"]:
            header, records = nosp_schema.load_nosp_dataset(ds["path"])
            prov = nosp_schema.load_provenance(ds["path"], header)
            seed = int(ds["seed"])
            n = len(records)
            positions = np.stack([np.asarray(records["pose"]["posX"], dtype=np.float64),
                                  np.asarray(records["pose"]["posY"], dtype=np.float64),
                                  np.asarray(records["pose"]["posZ"], dtype=np.float64)], axis=1)
            center = np.array([(prov["aabb_min_x"] + prov["aabb_max_x"]) / 2.0,
                               (prov["aabb_min_y"] + prov["aabb_max_y"]) / 2.0,
                               (prov["aabb_min_z"] + prov["aabb_max_z"]) / 2.0])
            for split in SPLITS:
                if split == "interleaved":
                    fold = split_interleaved(n, seed)
                else:
                    fold = split_cap_holdout(positions, center, seed)
                unit = f"seed{seed}_{split}"
                csv_path = ctx.stage_dir / unit / "split.csv"
                _write_split_csv(csv_path, fold)
                counts = {lab: int(np.count_nonzero(fold == lab)) for lab in ("train", "calib", "test")}
                units.append({"unit": unit, "seed": seed, "split": split, "dataset": ds["path"],
                              "split_csv": str(csv_path), "n": n, "counts": counts})
        return {"units": units}
    return Stage(name, fn, "interleaved + cap_holdout split.csv per dataset")


def signals_stage(name: str = "signals") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(EXE_KNN, OWNER_KNN)
        p = ctx.p
        out: Dict[str, Any] = {}
        for u in ctx.out["units"]:
            udir = ctx.stage_dir / u["unit"]
            udir.mkdir(parents=True, exist_ok=True)
            per_k: Dict[str, Dict[str, str]] = {}
            for k in p["k_values"]:
                files: Dict[str, str] = {}
                for fold in ("calib", "test"):
                    dst = udir / f"signals_{fold}_k{k}.csv"
                    fc.run([exe, "signals", "--dataset", u["dataset"], "--split", u["split_csv"],
                            "--fold", fold, "--k", k, "--eps-flat", p["eps_flat"],
                            "--retention", p["retention"], "--out", dst],
                           log=udir / f"signals_{fold}_k{k}.log")
                    files[fold] = str(dst)
                per_k[str(k)] = files
            out[u["unit"]] = per_k
        return {"signals": out}
    return Stage(name, fn, "nosp_knn_confidence signals, calib + test, per k")


def _fit_args(thresholds_path: Path, signals_path: str, k: int, p: Dict[str, Any]) -> List[Any]:
    return [fc.PY, FIT_GATE, "fit", "--signals", signals_path, "--k", k, "--out", thresholds_path,
            "--precision", p["precision"], "--confidence", p["confidence"],
            "--eps-flat", p["eps_flat"], "--retention", p["retention"]]


def calibrate_stage(name: str = "calibrate") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        if K_GATE not in p["k_values"]:
            raise fc.StepFailed(f"k_values {p['k_values']} must contain the gate k = {K_GATE}")
        thresholds: Dict[str, str] = {}
        sweeps: Dict[str, Dict[str, str]] = {}
        conformal: Dict[str, str] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            udir = ctx.stage_dir / unit
            sig = ctx.out["signals"][unit]
            kg = str(K_GATE)
            thr_path = udir / "thresholds.json"
            fc.run(_fit_args(thr_path, sig[kg]["calib"], K_GATE, p), log=udir / "fit_gate_k5.log")
            thresholds[unit] = str(thr_path)
            sweeps[unit] = {}
            for k in p["k_values"]:
                if k == K_GATE:  # the gate's own thresholds.json is the k = K_GATE sweep point
                    sweeps[unit][str(k)] = str(thr_path)
                    continue
                sweep_path = udir / f"sweep_k{k}.json"
                fc.run(_fit_args(sweep_path, sig[str(k)]["calib"], k, p),
                       log=udir / f"fit_gate_sweep_k{k}.log")
                sweeps[unit][str(k)] = str(sweep_path)
            conf_path = udir / "conformal.json"
            fc.run([fc.PY, FIT_GATE, "conformal-check", "--signals", sig[kg]["calib"], sig[kg]["test"],
                    "--k", K_GATE, "--resplits", p["conformal_resplits"], "--seed", u["seed"],
                    "--out", conf_path, "--precision", p["precision"], "--confidence", p["confidence"]],
                   log=udir / "conformal.log")
            conformal[unit] = str(conf_path)
        return {"thresholds": thresholds, "sweeps": sweeps, "conformal": conformal}
    return Stage(name, fn, "fit_gate.py fit (gate k, sweep per k) + conformal-check")


def heldout_stage(name: str = "heldout_cpp") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(EXE_KNN, OWNER_KNN)
        heldout: Dict[str, str] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            hdir = ctx.stage_dir / unit / "heldout"
            hdir.mkdir(parents=True, exist_ok=True)
            fc.run([exe, "heldout", "--dataset", u["dataset"], "--split", u["split_csv"],
                    "--thresholds", ctx.out["thresholds"][unit], "--out", hdir],
                   log=hdir.parent / "heldout.log")
            heldout[unit] = str(hdir / "heldout_summary.csv")
        return {"heldout": heldout}
    return Stage(name, fn, "nosp_knn_confidence heldout (live re-measurement, every arm)")


def paths_stage(name: str = "paths") -> Stage:
    def fn(ctx: Context):
        knn = S.require_binary(EXE_KNN, OWNER_KNN)
        heat = S.require_binary(EXE_HEATMAP, OWNER_HEATMAP)
        p = ctx.p
        unit = ctx.out["units"][0]
        mdir = ctx.stage_dir / "radius_map"
        pdir = ctx.stage_dir / "paths"
        mdir.mkdir(parents=True, exist_ok=True)
        pdir.mkdir(parents=True, exist_ok=True)
        # The map's mesh is the dataset's own mesh (absolute path from provenance), not a name
        # resolved against the working directory.
        mesh_path = nosp_schema.load_provenance(unit["dataset"])["mesh_path"]
        fc.run([heat, "--out", mdir, "--mesh", mesh_path, "--anchors", p["heatmap_anchors"],
                "--rays", p["heatmap_rays"]], log=ctx.stage_dir / "heatmap.log")
        rmap = mdir / "map.nospvrm"
        if not rmap.is_file():
            raise fc.StepFailed(f"nosp_validity_heatmap wrote no {rmap}")
        fc.run([knn, "paths", "--dataset", unit["dataset"], "--split", unit["split_csv"],
                "--thresholds", ctx.out["thresholds"][unit["unit"]], "--paths", p["paths"],
                "--hz", p["path_hz"], "--duration", p["path_duration"], "--rays", p["path_rays"],
                "--seed", p["path_seed"], "--radius-map", rmap, "--out", pdir],
               log=ctx.stage_dir / "paths.log")
        return {"paths_summary": str(pdir / "summary.csv"), "paths_unit": unit["unit"],
                "radius_map": str(rmap)}
    return Stage(name, fn, "radius map + nosp_knn_confidence paths (reported, not gated)")


def _report(ctx: Context, rows: List[Dict[str, Any]], result: Any, expected: int,
            arm_rows: Dict[str, Dict[str, Dict[str, Any]]], thresholds_doc: Dict[str, Dict[str, Any]],
            sweeps_doc: Dict[str, Dict[str, Dict[str, Any]]], conformal_doc: Dict[str, Dict[str, Any]],
            path_rows: List[List[Any]]) -> str:
    p = ctx.p
    lines: List[str] = [
        f"# {IDEA.name} -- kNN confidence gate summary ({ctx.mode} run)", "",
        f"**Gate (declared):** {GATE}", "",
        f"**Verdict: {result.verdict} -- {result.passed}/{result.total} units pass "
        f"(expected {expected} units)**", "",
        f"Detail: {result.detail}", ""]
    if ctx.mode == "quick":
        lines += ["Quick mode: wiring only, never a verdict (PLAYGROUND_RULES rule 5).", ""]

    lines += ["## Gate table (G1 arm, per seed x split)", ""]
    table_rows = []
    for r in rows:
        table_rows.append([r["unit"], _fmt(r["precision_nonflat"]), _fmt(r["coverage_nonflat"]),
                           _fmt(r["coverage_distance_only"]), _fmt(r["coverage_gain_pp"], 2),
                           "yes" if GATE_SPEC.unit_passes(r) else "no"])
    lines += _md_table(["unit", "precision_nonflat (G1)", "coverage_nonflat (G1)",
                        "coverage_nonflat (distance-only)", "coverage_gain_pp", "passes gate"],
                       table_rows) + [""]

    lines += ["## Precision-coverage per arm per unit (held-out test, live measurement)", ""]
    pc_rows = []
    for unit, arms in arm_rows.items():
        for arm in ALL_ARMS:
            a = arms.get(arm)
            if a is None:
                continue
            pc_rows.append([unit, arm, int(a["accepted_nonflat"]), _fmt(a["precision_nonflat"]),
                            _fmt(a["coverage_nonflat"]), _fmt(a["precision_all"]),
                            _fmt(a["coverage_all"]), int(a["parity_mismatches"])])
    lines += _md_table(["unit", "arm", "accepted (non-flat)", "precision (non-flat)",
                        "coverage (non-flat)", "precision (all)", "coverage (all)",
                        "parity mismatches"], pc_rows) + [""]

    lines += ["## Signal ablation (test, non-flat precision / coverage per unit)", ""]
    headers = ["arm", "signals"] + list(arm_rows.keys())
    abl_rows = []
    for arm in ALL_ARMS:
        cells = []
        for unit, arms in arm_rows.items():
            a = arms.get(arm)
            cells.append("n/a" if a is None else
                         f"{_fmt(a['precision_nonflat'])} / {_fmt(a['coverage_nonflat'])}")
        abl_rows.append([arm, ARM_SIGNALS[arm]] + cells)
    lines += _md_table(headers, abl_rows) + [""]

    lines += ["## Calibrated thresholds (k = gate k, calibration fold)", ""]
    th_rows = []
    for unit, doc in thresholds_doc.items():
        for arm in ("g1", "distance_only"):
            a = doc["arms"][arm]
            th_rows.append([unit, arm, a["agree_min"], a["margin_min"], a["dist_max"],
                            a["feasible"], _fmt(a["calib_precision_nonflat"]),
                            _fmt(a["calib_cp_lower"]), _fmt(a["calib_coverage_nonflat"])])
    lines += _md_table(["unit", "arm", "agree_min", "margin_min", "dist_max", "feasible",
                        "calib precision", "calib CP lower", "calib coverage"], th_rows) + [""]

    lines += ["## Conformal check (random resplits of calib + test, g1; reported, not gated)", ""]
    cf_rows = []
    for unit, doc in conformal_doc.items():
        cf_rows.append([unit, doc["resplits"], doc["resplits_with_acceptance"], doc["resplits_pass"],
                        _fmt(doc["fraction_pass_of_accepting"], 3), doc["resplits_no_acceptance"],
                        doc["resplits_infeasible_fit"], _fmt(doc["median_precision"])])
    lines += _md_table(["unit", "resplits", "with acceptance", "precision >= target",
                        "fraction (of accepting)", "no acceptance", "infeasible fit",
                        "median precision"], cf_rows) + [""]

    lines += ["## k sweep (calibration fold, g1 arm; reported, not gated)", ""]
    sw_rows = []
    for unit, per_k in sweeps_doc.items():
        for k, doc in per_k.items():
            a = doc["arms"]["g1"]
            sw_rows.append([unit, k, a["feasible"], a["agree_min"], a["margin_min"], a["dist_max"],
                            _fmt(a["calib_precision_nonflat"]), _fmt(a["calib_cp_lower"]),
                            _fmt(a["calib_coverage_nonflat"])])
    lines += _md_table(["unit", "k", "feasible", "agree_min", "margin_min", "dist_max",
                        "calib precision", "calib CP lower", "calib coverage"], sw_rows) + [""]

    lines += ["## Path replay (first unit's thresholds; reported, not gated)", ""]
    if path_rows:
        lines += _md_table(["path", "arm", "frames", "skip rate", "mean rho (non-flat)",
                            "min rho (non-flat)", "% frames rho >= 0.97"], path_rows)
    else:
        lines.append("(no path rows)")
    lines += [""]
    lines += [f"Units: {len(rows)} (expected {expected}). Configuration: k_values {p['k_values']}, "
              f"k_gate {K_GATE}, precision {p['precision']}, confidence {p['confidence']}.", ""]
    return "\n".join(lines) + "\n"


def gate_stage(name: str = "gate") -> Stage:
    def fn(ctx: Context):
        expected = len(ctx.p["seeds"]) * len(SPLITS)
        rows: List[Dict[str, Any]] = []
        arm_rows: Dict[str, Dict[str, Dict[str, Any]]] = {}
        thresholds_doc: Dict[str, Dict[str, Any]] = {}
        sweeps_doc: Dict[str, Dict[str, Dict[str, Any]]] = {}
        conformal_doc: Dict[str, Dict[str, Any]] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            hrows = _read_rows(ctx.out["heldout"][unit])
            arms = {str(r["arm"]): r for r in hrows}
            arm_rows[unit] = arms
            g1, base = arms.get("g1"), arms.get("distance_only")
            if g1 is None or base is None:
                raise fc.StepFailed(f"{unit}: heldout_summary.csv lacks the g1 or distance_only row")
            gain = 100.0 * (g1["coverage_nonflat"] - base["coverage_nonflat"])
            rows.append({"unit": unit,
                         "precision_nonflat": _num(g1["precision_nonflat"]),
                         "coverage_nonflat": _num(g1["coverage_nonflat"]),
                         "coverage_distance_only": _num(base["coverage_nonflat"]),
                         "coverage_gain_pp": _num(gain)})
            thresholds_doc[unit] = json_load(ctx.out["thresholds"][unit])
            sweeps_doc[unit] = {k: json_load(path) for k, path in ctx.out["sweeps"][unit].items()}
            conformal_doc[unit] = json_load(ctx.out["conformal"][unit])

        result = GATE_SPEC.evaluate(
            [{key: r[key] for key in ("unit", "precision_nonflat", "coverage_nonflat",
                                      "coverage_gain_pp")} for r in rows],
            expected=expected)

        # Reported context (not criteria).
        arm_table = {unit: {arm: _arm_row(r) for arm, r in arms.items()}
                     for unit, arms in arm_rows.items()}
        path_rows = _path_table(ctx.out["paths_summary"])

        report_path = ctx.stage_dir / "reports" / "knn_confidence_summary.md"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(_report(ctx, rows, result, expected, arm_table, thresholds_doc,
                                       sweeps_doc, conformal_doc, path_rows), encoding="utf-8")

        precisions = [r["precision_nonflat"] for r in rows if r["precision_nonflat"] is not None]
        coverages = [r["coverage_nonflat"] for r in rows if r["coverage_nonflat"] is not None]
        gains = [r["coverage_gain_pp"] for r in rows if r["coverage_gain_pp"] is not None]
        if precisions:
            ctx.metrics["min_precision_nonflat"] = min(precisions)
        if coverages:
            ctx.metrics["min_coverage_nonflat"] = min(coverages)
        if gains:
            ctx.metrics["min_coverage_gain_pp"] = min(gains)
        ctx.metrics["units_measured"] = float(len(rows))
        parity = sum(int(_arm_row(arms["g1"])["parity_mismatches"]) for arms in arm_rows.values()
                     if "g1" in arms)
        ctx.metrics["parity_mismatches_g1"] = float(parity)

        decision = ctx.decide_gate(result, report=report_path.relative_to(ctx.root).as_posix(),
                                   note=f"gate rows: {len(rows)}; parity mismatches (g1): {parity}")
        return {"gate_rows": rows, **decision}
    return Stage(name, fn, "PASS/FAIL on the G1 gate over every seed x split (GateSpec)")


def json_load(path: Any) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _arm_row(r: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "accepted_nonflat": r["accepted_nonflat"], "passed_nonflat": r["passed_nonflat"],
        "precision_nonflat": _num(r["precision_nonflat"]),
        "coverage_nonflat": _num(r["coverage_nonflat"]),
        "precision_all": _num(r["precision_all"]), "coverage_all": _num(r["coverage_all"]),
        "parity_mismatches": r["parity_mismatches"],
    }


def _path_table(summary: str) -> List[List[Any]]:
    out: List[List[Any]] = []
    if not Path(summary).is_file():
        return out
    rows = _read_rows(summary)
    arm_rank = {arm: i for i, arm in enumerate(PATH_ARMS)}
    rows.sort(key=lambda r: (str(r["path"]), arm_rank.get(str(r["arm"]), len(PATH_ARMS))))
    for r in rows:
        out.append([r["path"], r["arm"], int(r["frames"]), _fmt(r["skip_rate"]),
                    _fmt(r["mean_rho_nonflat"]), _fmt(r["min_rho_nonflat"]),
                    _fmt(r["pct_frames_pass"], 2)])
    return out


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=PARAMS,
    stages=[dataset_stage(), split_stage(), signals_stage(), calibrate_stage(),
            heldout_stage(), paths_stage(), gate_stage()],
)

if __name__ == "__main__":
    PIPE.main()
