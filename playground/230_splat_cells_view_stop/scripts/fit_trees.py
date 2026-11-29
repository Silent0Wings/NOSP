"""
Idea 230: the tree models of the policy (scikit-learn and LightGBM from tools/tabular/.venv). Started by scripts/run_flow.py
with that interpreter (-B) and the stage's time limit; stdout and stderr go to a log. It imports numpy, cells_core and
tree_flat only. A missing library or a wrong version ends the job with exit 4 and a clear line; no model is dropped.

    fit_trees.py --versions OUT.json
    fit_trees.py --job JOB.json

JOB.json keys:
  truth_dir_train, truth_dir_calib  folders of the truth pass: truth.csv, cellmax.f32 (float32 views x cells) and
                                    cellfeat.f32 (float32 views x cells x 5). The cell count is read from the file sizes.
  ladder                            the stop levels, ascending (rung r is ladder[r])
  level_db, slack_db, eps           the PSNR bar, the slack of the loosest rung, and the contribution threshold
  seed                              the seed of every model and of the row draw
  sizes                             FLAT keys, as run_flow.py writes them (quick runs have tree counts cut):
                                     level_rf_trees, level_rf_depth, level_gbt_trees, level_gbt_leaves, level_gbt_rate,
                                     mask_rf_union_trees, mask_rf_union_features, mask_gbt_cell_trees,
                                     mask_gbt_cell_leaves, mask_gbt_cell_rate, mask_gbt_cell_rows, mask_rf_leaf_sizes
  require_versions                  {"scikit-learn": "1.6.1", "lightgbm": "4.6.0"}: another version ends the job (exit 4)
  out_dir, result                   where the models and the result.json go

Written to out_dir. Every .npz has header (int32 4) and the flat arrays under the names run_flow.py reads: roots (int32),
feature (int32), thr (float32, the flat thresholds), left, right (int32), value (float32); a leaf has feature -1.
  level_rf.npz, level_gbt.npz       level models: calib_lib, calib_flat (predictions on the calib views), calib_target
  mask_rf_leaf<L>.npz               mask forests: leaf_row (int32 per node, -1 on a split), leaf_mask (uint64, shape
                                    (leaves, 64): each leaf's undilated needed-cell mask packed by cells_core.pack_mask),
                                    calib_lib, calib_flat (tree-local leaf ids)
  mask_gbt.npz                      cell model: prior (float32 per cell), calib_lib, calib_flat (raw scores of every
                                    calib (view, cell) row)
result.json: "worst_parity" (the largest flat-versus-library difference over all models; run_flow.py stops above 1e-4),
"models" (rows, seconds, parity_max, trees, nodes per model), "views_train", "views_calib", "cells", "versions".
Every model's flat file is checked against the library's own prediction on the calib rows; a difference above the
tolerance ends the job with exit 1.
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

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import cells_core as CC  # noqa: E402  (pure numpy, this idea)
import tree_flat as TF  # noqa: E402  (numpy at import; the libraries are imported inside its functions)

FEATURE_COLS = [f"f{i}" for i in range(8)]
N_VIEW = 8                 # view numbers per view (plan 2.4)
N_CELL = 5                 # cell numbers per (view, cell) row (plan 3.4, CellFeatures)
N_MASK = N_VIEW + N_CELL + 1   # + the cell's prior: 14 inputs of the cell model


# -- reading the truth pass ----------------------------------------------------------------------------------------------

def load_truth(folder: Path, ladder: np.ndarray, level_db: float, slack_db: float, eps: float) -> Dict[str, Any]:
    """The truth pass of one split. Returns features (views, 8) float32, the level target lstar (views,), the needed
    matrix (views, cells) bool and the cell numbers (views, cells, 5) float32. Refuses a row that is not ok, a PSNR
    column count that differs from the ladder, and a file whose size does not match the rows."""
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
        raise ValueError(f"{folder / 'truth.csv'}: the psnr columns do not match the ladder of {len(ladder)} rungs")
    if not rows:
        raise ValueError(f"{folder / 'truth.csv'} has no views")
    not_ok = sum(1 for row in rows if row["ok"].strip().lower() not in ("1", "true"))
    if not_ok:
        raise ValueError(f"{folder / 'truth.csv'}: {not_ok} views are not ok")
    views = len(rows)
    feats = np.array([[float(row[c]) for c in FEATURE_COLS] for row in rows], np.float32)
    psnr = np.array([[float(row[c]) for c in psnr_names] for row in rows], np.float64)
    cellmax_raw = np.fromfile(folder / "cellmax.f32", "<f4")
    if cellmax_raw.size == 0 or cellmax_raw.size % views:
        raise ValueError(f"{folder / 'cellmax.f32'}: {cellmax_raw.size} values do not fit {views} views")
    cells = cellmax_raw.size // views
    cellmax = cellmax_raw.reshape(views, cells)
    cellfeat_raw = np.fromfile(folder / "cellfeat.f32", "<f4")
    if cellfeat_raw.size != views * cells * N_CELL:
        raise ValueError(f"{folder / 'cellfeat.f32'}: {cellfeat_raw.size} values, expected {views * cells * N_CELL}")
    return {"views": views, "cells": cells, "feats": feats,
            "lstar": CC.lstar_log10(psnr, ladder, level_db, slack_db),
            "need": CC.needed(cellmax, eps),
            "cellfeat": cellfeat_raw.reshape(views, cells, N_CELL)}


def cell_rows(truth: Mapping[str, Any], prior: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """The cell model's inputs for the flat (view, cell) indices idx: 8 view numbers, 5 cell numbers, the cell's prior.
    float32 (len(idx), 14), the layout of tree_flat's flat cell model."""
    cells = int(truth["cells"])
    v, c = idx // cells, idx % cells
    cf = truth["cellfeat"].reshape(-1, N_CELL)[idx]
    return np.concatenate([truth["feats"][v], cf, prior[c].reshape(-1, 1)], axis=1).astype(np.float32)


def split_mask_rows(need: np.ndarray, rows_max: int, seed: int) -> np.ndarray:
    """The flat (view, cell) indices the cell model trains on: every needed row, then a seeded draw of not-needed rows
    up to rows_max in all. Sorted ascending."""
    flat = np.asarray(need, bool).reshape(-1)
    pos = np.flatnonzero(flat)
    neg = np.flatnonzero(~flat)
    take = max(0, min(neg.size, int(rows_max) - pos.size))
    if take < neg.size and take > 0:
        # an even, seeded stride over the not-needed rows (no random numbers: the same rows on every run)
        offset = int(seed) % neg.size
        chosen = neg[(offset + (np.arange(take, dtype=np.int64) * neg.size) // take) % neg.size]
    else:
        chosen = neg[:take] if take < neg.size else neg
    return np.sort(np.concatenate([pos, np.asarray(chosen, np.int64)]))


# -- training (names start with train_: the only place random draws may be made) -------------------------------------

def train_level(kind: str, x: np.ndarray, y: np.ndarray, seed: int, size: Mapping[str, Any]) -> Any:
    """One level model. 'rf': scikit-learn random forest (trees, depth). 'gbt': LightGBM (trees, leaves, rate). The target
    is the level's log10 (a regression), so the score is the plain mean or the raw sum of the leaves."""
    if kind == "rf":
        sk = TF.require_library("sklearn.ensemble")
        model = sk.RandomForestRegressor(n_estimators=int(size["trees"]), max_depth=int(size["depth"]),
                                         random_state=int(seed), n_jobs=-1)
        model.fit(np.asarray(x, np.float32), np.asarray(y, np.float64))
        return model
    if kind == "gbt":
        return train_lgbm(x, y, seed, int(size["trees"]), int(size["leaves"]), float(size["rate"]), threads=1)
    raise ValueError(f"unknown level model {kind!r}")


def train_mask_rf(x: np.ndarray, need: np.ndarray, seed: int, leaf: int, size: Mapping[str, Any]) -> Any:
    """The mask forest: scikit-learn random forest on the needed matrix (multi-output), no bootstrap, max_features of
    the view numbers per split, min_samples_leaf = leaf. Only its partition is used (tree_flat.leaf_union_masks)."""
    sk = TF.require_library("sklearn.ensemble")
    model = sk.RandomForestRegressor(n_estimators=int(size["trees"]), max_features=int(size["max_features"]),
                                     min_samples_leaf=int(leaf), bootstrap=False, random_state=int(seed), n_jobs=-1)
    model.fit(np.asarray(x, np.float32), np.asarray(need, np.float64))
    return model


def train_mask_gbt(x: np.ndarray, y: np.ndarray, seed: int, size: Mapping[str, Any]) -> Any:
    """The cell model: LightGBM on the (view, cell) rows, 0/1 target fitted as a regression."""
    return train_lgbm(x, y, seed, int(size["trees"]), int(size["leaves"]), float(size["rate"]), threads=-1)


def train_lgbm(x: np.ndarray, y: np.ndarray, seed: int, trees: int, leaves: int, rate: float, threads: int) -> Any:
    """LightGBM regressor, deterministic, row-wise histograms (as idea 217)."""
    lgb = TF.require_library("lightgbm")
    model = lgb.LGBMRegressor(n_estimators=trees, num_leaves=leaves, learning_rate=rate, random_state=int(seed),
                              n_jobs=int(threads), verbose=-1, deterministic=True, force_row_wise=True)
    model.fit(np.asarray(x, np.float32), np.asarray(y, np.float64))
    return model


# -- export and library predictions ---------------------------------------------------------------------------------------

def export_tree(model: Any, boosted: bool, n_features: int, value: bool = True) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """(header, arrays) of a fitted tree model: boosted (LightGBM, sum of leaves) or a random forest (mean of leaves)."""
    if boosted:
        return TF.flatten_trees(TF.lightgbm_nodes(model.booster_), TF.MODE_SUM, n_features)
    return TF.flatten_trees(TF.sklearn_nodes(model, value), TF.MODE_MEAN, n_features)


def library_predict(model: Any, boosted: bool, x: np.ndarray) -> np.ndarray:
    """The library's own prediction: booster.predict(raw_score=True) for LightGBM, predict for scikit-learn."""
    if boosted:
        return np.asarray(model.booster_.predict(np.asarray(x, np.float32), raw_score=True), np.float64)
    return np.asarray(model.predict(np.asarray(x, np.float32)), np.float64)


NPZ_NAMES = {"roots": "roots", "feature": "feature", "threshold": "thr", "left": "left", "right": "right",
             "value": "value"}  # the names run_flow.py reads (its tree arrays use 'thr')


def save_model(path: Path, header: np.ndarray, arrays: Mapping[str, np.ndarray], extra: Mapping[str, Any]) -> None:
    """Write one model: the header, the flat arrays under the names run_flow.py reads, and the extra arrays."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data: Dict[str, Any] = {"header": np.asarray(header, "<i4")}
    for key in TF.FOREST_KEYS:
        data[NPZ_NAMES[key]] = np.asarray(arrays[key])
    data.update(extra)
    np.savez(path, **data)


def _sizes(flat: Mapping[str, Any]) -> Dict[str, Any]:
    """The nested size record of each model, read from the flat job keys that run_flow.py writes. A missing key stops the
    job with its name."""
    def need(key: str) -> Any:
        if key not in flat:
            raise ValueError(f"job sizes: missing key {key!r} (run_flow.py writes the flat size keys)")
        return flat[key]
    return {
        "level_rf": {"trees": int(need("level_rf_trees")), "depth": int(need("level_rf_depth"))},
        "level_gbt": {"trees": int(need("level_gbt_trees")), "leaves": int(need("level_gbt_leaves")),
                      "rate": float(need("level_gbt_rate"))},
        "mask_rf": {"trees": int(need("mask_rf_union_trees")), "max_features": int(need("mask_rf_union_features")),
                    "leaf_sizes": [int(v) for v in need("mask_rf_leaf_sizes")]},
        "mask_gbt": {"trees": int(need("mask_gbt_cell_trees")), "leaves": int(need("mask_gbt_cell_leaves")),
                     "rate": float(need("mask_gbt_cell_rate")), "rows_max": int(need("mask_gbt_cell_rows"))},
    }


# -- the fits -----------------------------------------------------------------------------------------------------------------

def fit_level(kind: str, tr: Mapping[str, Any], ca: Mapping[str, Any], seed: int, size: Mapping[str, Any],
              out_dir: Path) -> Dict[str, Any]:
    """One level model, fitted on the train views, checked on the calib views."""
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


def fit_mask_rf(tr: Mapping[str, Any], ca: Mapping[str, Any], seed: int, leaf: int, size: Mapping[str, Any],
                out_dir: Path) -> Dict[str, Any]:
    """One mask forest: the union of the needed masks per leaf (undilated; the flow dilates them), the flat walk checked
    against scikit-learn's apply() on the calib views (leaf ids, tree-local)."""
    t0 = time.time()
    model = train_mask_rf(tr["feats"], tr["need"], seed, leaf, size)
    header, arrays = export_tree(model, False, N_VIEW, value=False)
    roots = np.asarray(arrays["roots"], np.int64)
    ids, masks = TF.leaf_union_masks(TF.forest_apply(arrays, tr["feats"]), tr["need"])
    leaf_row = np.full(int(header[3]), -1, np.int32)
    leaf_row[ids] = np.arange(ids.size, dtype=np.int32)
    lib_local = np.asarray(model.apply(np.asarray(ca["feats"], np.float32)), np.float64)
    flat_local = (TF.forest_apply(arrays, ca["feats"]) - roots).astype(np.float64)
    worst = TF.check_flat_parity(flat_local, lib_local, f"mask rf leaf {leaf}")
    packed = np.array([CC.pack_mask(m) for m in masks], dtype=np.uint64).reshape(-1, CC.MASK_WORDS)
    save_model(out_dir / f"mask_rf_leaf{leaf}.npz", header, arrays,
               {"leaf_row": leaf_row, "leaf_mask": packed, "calib_lib": lib_local, "calib_flat": flat_local,
                "parity_max": np.float64(worst)})
    return {"rows": int(tr["views"]), "seconds": round(time.time() - t0, 2), "parity_max": worst,
            "trees": int(header[2]), "nodes": int(header[3]), "leaves": int(ids.size), "leaf_size": int(leaf)}


def fit_mask_gbt(tr: Mapping[str, Any], ca: Mapping[str, Any], seed: int, size: Mapping[str, Any],
                 out_dir: Path) -> Dict[str, Any]:
    """The cell model on the sampled (view, cell) rows; every calib (view, cell) row is scored by the library and by the
    flat file."""
    t0 = time.time()
    if int(tr["cells"]) != int(ca["cells"]):
        raise ValueError(f"train has {tr['cells']} cells, calib {ca['cells']}")
    prior = tr["need"].mean(axis=0).astype(np.float32)
    sel = split_mask_rows(tr["need"], int(size["rows_max"]), seed)
    x_tr = cell_rows(tr, prior, sel)
    y_tr = tr["need"].reshape(-1)[sel].astype(np.float64)
    model = train_mask_gbt(x_tr, y_tr, seed, size)
    header, arrays = export_tree(model, True, N_MASK)
    x_ca = cell_rows(ca, prior, np.arange(int(ca["views"]) * int(ca["cells"]), dtype=np.int64))
    lib = library_predict(model, True, x_ca)
    flat = TF.forest_predict(header, arrays, x_ca)
    worst = TF.check_flat_parity(flat, lib, "mask gbt")
    save_model(out_dir / "mask_gbt.npz", header, arrays,
               {"prior": prior, "calib_lib": lib, "calib_flat": flat, "parity_max": np.float64(worst)})
    return {"rows": int(sel.size), "calib_rows": int(x_ca.shape[0]), "seconds": round(time.time() - t0, 2),
            "parity_max": worst, "trees": int(header[2]), "nodes": int(header[3])}


def fit_job(job: Dict[str, Any]) -> Dict[str, Any]:
    """Every model of the job. Returns the result record (written as result.json by main)."""
    ladder = np.asarray(job["ladder"], np.float64)
    level_db, slack_db, eps = float(job["level_db"]), float(job["slack_db"]), float(job["eps"])
    seed, sizes, out_dir = int(job["seed"]), _sizes(job["sizes"]), Path(job["out_dir"])
    tr = load_truth(Path(job["truth_dir_train"]), ladder, level_db, slack_db, eps)
    ca = load_truth(Path(job["truth_dir_calib"]), ladder, level_db, slack_db, eps)
    if tr["cells"] != ca["cells"]:
        raise ValueError(f"train has {tr['cells']} cells, calib {ca['cells']}")
    result: Dict[str, Any] = {"views_train": int(tr["views"]), "views_calib": int(ca["views"]),
                              "cells": int(tr["cells"]), "models": {}}
    jobs: List[Tuple[str, Any]] = []
    for kind in ("rf", "gbt"):
        jobs.append((f"level_{kind}", lambda k=kind: fit_level(k, tr, ca, seed, sizes[f"level_{k}"], out_dir)))
    for leaf in sizes["mask_rf"]["leaf_sizes"]:
        jobs.append((f"mask_rf_leaf{int(leaf)}",
                     lambda lf=int(leaf): fit_mask_rf(tr, ca, seed, lf, sizes["mask_rf"], out_dir)))
    jobs.append(("mask_gbt", lambda: fit_mask_gbt(tr, ca, seed, sizes["mask_gbt"], out_dir)))
    for name, run in jobs:
        rec = run()
        result["models"][name] = rec
        print(f"fit_trees: {name}: rows {rec['rows']}, flat parity {rec['parity_max']:.3g}, {rec['seconds']} s",
              flush=True)
    result["worst_parity"] = max(float(m["parity_max"]) for m in result["models"].values())
    return result


# -- libraries and versions --------------------------------------------------------------------------------------------------

def versions() -> Dict[str, str]:
    """The Python, numpy, scikit-learn and LightGBM versions. A missing library raises ImportError (exit 4 in main)."""
    sk = TF.require_library("sklearn")
    lgb = TF.require_library("lightgbm")
    return {"python": sys.version.split()[0], "numpy": np.__version__, "scikit-learn": str(sk.__version__),
            "lightgbm": str(lgb.__version__)}


def version_problems(found: Mapping[str, str], required: Mapping[str, str]) -> List[str]:
    """One line per required library whose version is missing or differs from the plan's."""
    out: List[str] = []
    for name, want in required.items():
        got = found.get(name)
        if got is None:
            out.append(f"{name} not found")
        elif str(got) != str(want):
            out.append(f"{name} is {got}, the plan names {want}")
    return out


def _plain(value: Any) -> Any:
    """JSON hook: numpy scalars become Python numbers."""
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(f"not JSON: {type(value)}")


def main(argv: Optional[List[str]] = None) -> int:
    """Exit 0 when every model is written; 4 for a missing or wrong library; 1 for a parity or data error."""
    ap = argparse.ArgumentParser(description="idea 230 tree fits (tabular environment)")
    ap.add_argument("--versions", help="write the library versions to this json and exit")
    ap.add_argument("--job", help="the job file written by the flow")
    args = ap.parse_args(argv)
    try:
        if args.versions:
            info = versions()
            Path(args.versions).write_text(json.dumps(info, indent=1), encoding="utf-8")
            print(f"fit_trees versions: {info}", flush=True)
            return 0
        if not args.job:
            ap.error("--job or --versions is required")
        job = json.loads(Path(args.job).read_text(encoding="utf-8"))
        found = versions()
    except ImportError as exc:
        print(f"fit_trees: {exc}", flush=True)
        return 4
    wrong = version_problems(found, job.get("require_versions", {}))
    if wrong:
        print("fit_trees: wrong library version: " + "; ".join(wrong), flush=True)
        return 4
    try:
        result = fit_job(job)
    except (TF.ParityError, ValueError) as exc:
        print(f"fit_trees: {exc}", flush=True)
        return 1
    result["versions"] = found
    Path(job["result"]).write_text(json.dumps(result, indent=1, default=_plain), encoding="utf-8")
    print(f"fit_trees: {len(result['models'])} models written to {job['out_dir']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
