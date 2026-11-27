"""
Idea 217: the tree arms (random forest, boosted trees) fitted in the TABULAR environment (tools/tabular/.venv:
scikit-learn, LightGBM, numpy; no torch). Started as a subprocess by scripts/run_flow.py with that interpreter, -B and
the stage's time limit; stdout and stderr go to a log. It imports numpy, picker_core and picker_models only: never the
flow and never a _shared module. A missing library ends it with an error (picker_models.require_library); no arm is
dropped.

    fit_trees.py --versions OUT.json
    fit_trees.py --job JOB.json

JOB.json: data (an .npz with x_train (S, 31, 12), lr_train (S, 31), mesh_train (S,), x_val, lr_val, mesh_val: inputs, log
ratios and the mesh index of each state), out_dir, result, family ('rf' or 'gbt'), configs (cid, target, size), folds
(lists of mesh indexes), meshes, seeds, log_r, tree_rows_max, subsample_seed, parity_rows, quantiles, require_versions
(library name to the exact version the plan names; another version ends the job with exit code 4 before any fit).

Per setting: one model per fold, fitted on the training states of the OTHER folds' meshes and scored on the validation
states of the fold's meshes; one model per seed on all meshes. Every model is written as a flat file and checked against
the library's own prediction (scikit-learn's predict; booster.predict(raw_score=True) for LightGBM) on validation rows:
a difference above 0.0001 ends the job with an error. The thresholds tried later are the natural one and the given
quantiles of the pooled cross-fitted validation scores.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

warnings.filterwarnings("ignore", message="X does not have valid feature names")

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import picker_core as PC  # noqa: E402  (pure numpy, this idea)
import picker_models as PM  # noqa: E402  (numpy at import; the libraries are imported inside its functions)


def node_rows(x: np.ndarray, lr: np.ndarray, target: str, log_r: float) -> Tuple[np.ndarray, np.ndarray]:
    """Node rows (N, 12) and their target: the oracle's choice on the rows that count (a node under a rebuilt ancestor is
    left out), or the log ratio on every row."""
    rows = np.asarray(x, np.float32).reshape(-1, PC.NODE_FEATURES)
    if target == "choice":
        label, mask = PC.choice_labels(lr, PC.tree_neighbours(int(lr.shape[1]))[0], log_r)
        keep = mask.reshape(-1)
        return rows[keep], label.reshape(-1)[keep]
    if target == "ratio":
        return rows, np.asarray(lr, np.float64).reshape(-1)
    raise ValueError(f"unknown target {target!r}")


def fit_job(job: Dict[str, Any]) -> Dict[str, Any]:
    family = str(job["family"])
    d = np.load(job["data"])
    data = {k: np.asarray(d[k]) for k in ("x_train", "lr_train", "mesh_train", "x_val", "lr_val", "mesh_val")}
    out_dir = Path(job["out_dir"])
    all_meshes = list(range(int(job["meshes"])))
    seeds = [int(s) for s in job["seeds"]]
    log_r = float(job["log_r"])
    parity_x = data["x_val"].reshape(-1, PC.NODE_FEATURES)[: int(job["parity_rows"])].astype(np.float32)

    def take(split: str, meshes: Sequence[int]) -> Tuple[np.ndarray, np.ndarray]:
        sel = np.isin(data[f"mesh_{split}"], list(meshes))
        return data[f"x_{split}"][sel], data[f"lr_{split}"][sel]

    entries: Dict[str, Any] = {}
    for cfg in job["configs"]:
        cid, target, size = str(cfg["cid"]), str(cfg["target"]), dict(cfg["size"])
        entry: Dict[str, Any] = {"folds": {}, "seeds": {}, "flags": [], "parity_max": 0.0, "fit_rows": {}}
        t0 = time.time()

        def fit_one(meshes: Sequence[int], seed: int, name: str) -> Any:
            x, lr = take("train", meshes)
            rows, y = node_rows(x, lr, target, log_r)
            if rows.shape[0] == 0:
                raise RuntimeError(f"{cid} {name}: no training rows")
            keep = PC.split_subsample(rows.shape[0], int(job["tree_rows_max"]), int(job["subsample_seed"]) + int(seed))
            model = PM.train_tree_arm(family, rows[keep], y[keep], seed, size)
            header, arrays = PM.export_tree_model(family, model)
            path = out_dir / cid / f"{name}.bin"
            PM.write_forest(path, header, arrays)
            # The flat FILE (read back) against the library's own prediction: raw score for the boosted trees.
            worst = PM.check_flat_parity(PM.forest_predict(*PM.read_forest(path), parity_x),
                                         PM.library_scores(family, model, parity_x), f"{cid} {name}")
            entry["parity_max"] = max(float(entry["parity_max"]), worst)
            entry["fit_rows"][name] = int(keep.size)
            entry.setdefault("nodes", {})[name] = int(header[3])
            return model, f"{cid}/{name}.bin"

        pooled: List[np.ndarray] = []
        for k, fold in enumerate(job["folds"]):
            rest = [m for m in all_meshes if m not in fold] or list(fold)  # one mesh only (a quick run): fit on it
            model, file = fit_one(rest, seeds[0], f"fold{k}")
            entry["folds"][str(k)] = file
            xv, _ = take("val", fold)
            pooled.append(PM.library_scores(family, model, xv.reshape(-1, PC.NODE_FEATURES)))
        for seed in seeds:
            _, file = fit_one(all_meshes, seed, f"seed{seed}")
            entry["seeds"][str(seed)] = file
        entry["taus"] = PC.tau_candidates(np.concatenate(pooled), [float(q) for q in job["quantiles"]], float(cfg["natural"]))
        entry["seconds"] = round(time.time() - t0, 1)
        entries[cid] = entry
        print(f"fit_trees: {cid}: {len(entry['folds'])} fold models, {len(entry['seeds'])} seed models, flat parity "
              f"{entry['parity_max']:.3g}, {entry['seconds']} s", flush=True)
    return entries


def versions() -> Dict[str, str]:
    sk = PM.require_library("sklearn")
    lgb = PM.require_library("lightgbm")
    return {"python": sys.version.split()[0], "numpy": np.__version__, "scikit-learn": str(sk.__version__),
            "lightgbm": str(lgb.__version__)}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 217 tree fits (tabular environment)")
    ap.add_argument("--versions", help="write the library versions to this json and exit")
    ap.add_argument("--job", help="the job file written by the flow")
    args = ap.parse_args(argv)
    if args.versions:
        info = versions()
        Path(args.versions).write_text(json.dumps(info, indent=1), encoding="utf-8")
        print(f"fit_trees versions: {info}", flush=True)
        return 0
    if not args.job:
        ap.error("--job or --versions is required")
    job = json.loads(Path(args.job).read_text(encoding="utf-8"))
    found = versions()  # both libraries must import before anything is fitted
    wrong = PC.version_problems(found, job.get("require_versions", {}))
    if wrong:  # the plan names the versions; another one is an error, never a silent fit
        print("fit_trees: wrong library version: " + "; ".join(wrong), flush=True)
        return 4
    entries = fit_job(job)
    Path(job["result"]).write_text(json.dumps(entries, indent=1, default=float), encoding="utf-8")
    print(f"fit_trees: {len(entries)} settings written to {job['out_dir']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
