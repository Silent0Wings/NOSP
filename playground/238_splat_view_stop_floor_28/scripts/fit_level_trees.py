"""
Idea 238 (copy of winner 232): level-only tree fits (scikit-learn and LightGBM from tools/tabular/.venv).

Reuses cells_core and tree_flat from idea 230 read-only. Fits only level_rf and level_gbt (no mask models needed
because idea 232 keeps every cell inside the view frustum).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

import numpy as np

_PARENT_SCRIPTS = Path(__file__).resolve().parents[2] / "230_splat_cells_view_stop" / "scripts"
if str(_PARENT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_PARENT_SCRIPTS))

import cells_core as CC  # noqa: E402
import tree_flat as TF  # noqa: E402

FEATURE_COLS = [f"f{i}" for i in range(8)]
N_VIEW = 8
NPZ_NAMES = {"roots": "roots", "feature": "feature", "threshold": "thr", "left": "left", "right": "right",
             "value": "value"}


def load_level_truth(folder: Path, ladder: np.ndarray, level_db: float, slack_db: float) -> Dict[str, Any]:
    """Load view features and lstar regression targets from a truth folder (no cellfeat needed)."""
    folder = Path(folder)
    with open(folder / "truth.csv", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        names = list(reader.fieldnames or [])
        rows = list(reader)
    psnr_names = [f"psnr_{r}" for r in range(len(ladder))]
    absent = [c for c in FEATURE_COLS + psnr_names + ["ok"] if c not in names]
    if absent:
        raise ValueError(f"{folder / 'truth.csv'}: missing columns {absent}")
    if sum(1 for n in names if n.startswith("psnr_")) != len(ladder):
        raise ValueError(f"{folder / 'truth.csv'}: psnr columns do not match ladder of {len(ladder)} rungs")
    if not rows:
        raise ValueError(f"{folder / 'truth.csv'} has no views")
    not_ok = sum(1 for row in rows if row["ok"].strip().lower() not in ("1", "true"))
    if not_ok:
        raise ValueError(f"{folder / 'truth.csv'}: {not_ok} views are not ok")
    feats = np.array([[float(row[c]) for c in FEATURE_COLS] for row in rows], np.float32)
    psnr = np.array([[float(row[c]) for c in psnr_names] for row in rows], np.float64)
    return {"views": len(rows), "feats": feats, "lstar": CC.lstar_log10(psnr, ladder, level_db, slack_db)}


def train_level(kind: str, x: np.ndarray, y: np.ndarray, seed: int, size: Mapping[str, Any]) -> Any:
    if kind == "rf":
        sk = TF.require_library("sklearn.ensemble")
        model = sk.RandomForestRegressor(n_estimators=int(size["trees"]), max_depth=int(size["depth"]),
                                         random_state=int(seed), n_jobs=-1)
        model.fit(np.asarray(x, np.float32), np.asarray(y, np.float64))
        return model
    if kind == "gbt":
        lgb = TF.require_library("lightgbm")
        model = lgb.LGBMRegressor(n_estimators=int(size["trees"]), num_leaves=int(size["leaves"]),
                                  learning_rate=float(size["rate"]), random_state=int(seed),
                                  n_jobs=1, verbose=-1, deterministic=True, force_row_wise=True)
        model.fit(np.asarray(x, np.float32), np.asarray(y, np.float64))
        return model
    raise ValueError(f"unknown level model {kind!r}")


def export_tree(model: Any, boosted: bool, n_features: int) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    if boosted:
        return TF.flatten_trees(TF.lightgbm_nodes(model.booster_), TF.MODE_SUM, n_features)
    return TF.flatten_trees(TF.sklearn_nodes(model, True), TF.MODE_MEAN, n_features)


def library_predict(model: Any, boosted: bool, x: np.ndarray) -> np.ndarray:
    if boosted:
        return np.asarray(model.booster_.predict(np.asarray(x, np.float32), raw_score=True), np.float64)
    return np.asarray(model.predict(np.asarray(x, np.float32)), np.float64)


def save_model(path: Path, header: np.ndarray, arrays: Mapping[str, np.ndarray], extra: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data: Dict[str, Any] = {"header": np.asarray(header, "<i4")}
    for key in TF.FOREST_KEYS:
        data[NPZ_NAMES[key]] = np.asarray(arrays[key])
    data.update(extra)
    np.savez(path, **data)


def fit_level(kind: str, tr: Mapping[str, Any], ca: Mapping[str, Any], seed: int, size: Mapping[str, Any],
              out_dir: Path) -> Dict[str, Any]:
    t0 = time.time()
    boosted = kind == "gbt"
    model = train_level(kind, tr["feats"], tr["lstar"], seed, size)
    header, arrays = export_tree(model, boosted, N_VIEW)
    lib = library_predict(model, boosted, ca["feats"])
    flat = TF.forest_predict(header, arrays, ca["feats"])
    worst = TF.check_flat_parity(flat, lib, f"level {kind}")
    save_model(out_dir / f"level_{kind}.npz", header, arrays,
               {"calib_lib": lib, "calib_flat": flat, "calib_target": np.asarray(ca["lstar"], np.float64),
                "parity_max": np.float64(worst)})
    return {"rows": int(tr["views"]), "seconds": round(time.time() - t0, 2), "parity_max": worst,
            "trees": int(header[2]), "nodes": int(header[3]), "mode": int(header[1])}


def fit_job(job: Dict[str, Any]) -> Dict[str, Any]:
    ladder = np.asarray(job["ladder"], np.float64)
    level_db, slack_db = float(job["level_db"]), float(job["slack_db"])
    seed, flat_sizes, out_dir = int(job["seed"]), job["sizes"], Path(job["out_dir"])
    tr = load_level_truth(Path(job["truth_dir_train"]), ladder, level_db, slack_db)
    ca = load_level_truth(Path(job["truth_dir_calib"]), ladder, level_db, slack_db)
    sizes = {
        "rf": {"trees": int(flat_sizes["level_rf_trees"]), "depth": int(flat_sizes["level_rf_depth"])},
        "gbt": {"trees": int(flat_sizes["level_gbt_trees"]), "leaves": int(flat_sizes["level_gbt_leaves"]),
                "rate": float(flat_sizes["level_gbt_rate"])},
    }
    models: Dict[str, Any] = {}
    for kind in ("rf", "gbt"):
        rec = fit_level(kind, tr, ca, seed, sizes[kind], out_dir)
        models[f"level_{kind}"] = rec
        print(f"fit_level_trees: level_{kind}: rows {rec['rows']}, flat parity {rec['parity_max']:.3g}, "
              f"{rec['seconds']} s", flush=True)
    return {
        "views_train": int(tr["views"]),
        "views_calib": int(ca["views"]),
        "models": models,
        "worst_parity": max(float(m["parity_max"]) for m in models.values()),
    }


def versions() -> Dict[str, str]:
    sk = TF.require_library("sklearn")
    lgb = TF.require_library("lightgbm")
    return {"python": sys.version.split()[0], "numpy": np.__version__, "scikit-learn": str(sk.__version__),
            "lightgbm": str(lgb.__version__)}


def version_problems(found: Mapping[str, str], required: Mapping[str, str]) -> List[str]:
    out: List[str] = []
    for name, want in required.items():
        got = found.get(name)
        if got is None:
            out.append(f"{name} not found")
        elif str(got) != str(want):
            out.append(f"{name} is {got}, the plan names {want}")
    return out


def _plain(value: Any) -> Any:
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(f"not JSON: {type(value)}")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 232 level tree fits (tabular environment)")
    ap.add_argument("--versions", help="write the library versions to this json and exit")
    ap.add_argument("--job", help="the job file written by the flow")
    args = ap.parse_args(argv)
    try:
        if args.versions:
            info = versions()
            Path(args.versions).write_text(json.dumps(info, indent=1), encoding="utf-8")
            print(f"fit_level_trees versions: {info}", flush=True)
            return 0
        if not args.job:
            ap.error("--job or --versions is required")
        job = json.loads(Path(args.job).read_text(encoding="utf-8"))
        found = versions()
    except ImportError as exc:
        print(f"fit_level_trees: {exc}", flush=True)
        return 4
    wrong = version_problems(found, job.get("require_versions", {}))
    if wrong:
        print("fit_level_trees: wrong library version: " + "; ".join(wrong), flush=True)
        return 4
    try:
        result = fit_job(job)
    except (TF.ParityError, ValueError) as exc:
        print(f"fit_level_trees: {exc}", flush=True)
        return 1
    result["versions"] = found
    Path(job["result"]).write_text(json.dumps(result, indent=1, default=_plain), encoding="utf-8")
    print(f"fit_level_trees: {len(result['models'])} models written to {job['out_dir']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
