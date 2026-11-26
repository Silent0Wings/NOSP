"""
Idea 208: the forest arm (random forest classifier on the cheapest kept plane), fitted in the TABULAR environment
(tools/tabular/.venv: scikit-learn 1.6.1, numpy 2.0.2). Started as a subprocess by scripts/run_flow.py with that
interpreter, -B, a time limit, stdout and stderr to a log. Imports numpy, scikit-learn and scripts/tree_core.py only.

  fit_trees.py --input IN.npz --out DIR

IN.npz keys: fit_dir (n,3), fit_logr (n), fit_sah (n), fit_cost (n,K) cost on the kept planes (priced); inner_dir,
inner_logr, inner_sah, inner_cost for the inner cap rows; fresh_dir (m,3), fresh_logr (m); keep (K) kept plane ids.

The 12-setting grid is fitted for each seed on the FIT rows and scored on the INNER rows (pooled cost / pooled SAH).
The setting is chosen by tree_core.prefer_smallest on the mean inner ratio. The chosen setting is refitted per seed
(same random_state, same model) and its fresh picks are written. Fresh views never choose anything here.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

warnings.filterwarnings("ignore", message="X does not have valid feature names")

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tree_core as TC  # noqa: E402  (pure numpy, copied from idea 207)

SEEDS = (1337, 2024, 7)
GRID = [{"n_estimators": 64, "max_depth": d, "min_samples_leaf": leaf, "max_features": f}
        for d in (8, None) for leaf in (1, 2, 4) for f in ("sqrt", None)]  # 12 settings, idea 207's rf_pick grid


def train_rf_pick(X: np.ndarray, labels: np.ndarray, setting: Dict[str, Any], seed: int) -> Any:
    from sklearn.ensemble import RandomForestClassifier
    model = RandomForestClassifier(n_estimators=int(setting["n_estimators"]), max_depth=setting["max_depth"],
                                   min_samples_leaf=int(setting["min_samples_leaf"]),
                                   max_features=setting["max_features"], n_jobs=1, random_state=int(seed))
    return model.fit(X, labels)


def run(input_path: Path, out: Path) -> None:
    d = np.load(input_path)
    out.mkdir(parents=True, exist_ok=True)
    keep = np.asarray(d["keep"], np.int64)
    fit_cost = np.asarray(d["fit_cost"], np.float64)
    fit_sah = np.asarray(d["fit_sah"], np.float64)
    inner_cost = np.asarray(d["inner_cost"], np.float64)
    inner_sah = np.asarray(d["inner_sah"], np.float64)
    labels = keep[np.argmin(fit_cost / fit_sah[:, None], axis=1)]
    X_fit = TC.tree_features(d["fit_dir"], d["fit_logr"])
    X_in = TC.tree_features(d["inner_dir"], d["inner_logr"])
    X_fr = TC.tree_features(d["fresh_dir"], d["fresh_logr"])
    rows_in = np.arange(len(X_in))

    def inner_ratio(picks: np.ndarray) -> float:
        cols = np.searchsorted(keep, np.asarray(picks, np.int64))
        return float(inner_cost[rows_in, cols].sum() / inner_sah.sum())

    cpu0 = time.process_time()
    recs: List[Dict[str, Any]] = []
    for setting in GRID:
        ratios, nodes = [], []
        for seed in SEEDS:
            m = train_rf_pick(X_fit, labels, setting, seed)
            ratios.append(inner_ratio(m.predict(X_in)))
            nodes.append(int(sum(e.tree_.node_count for e in m.estimators_)))
        recs.append({"setting": setting, "inner_ratio_by_seed": dict(zip(map(str, SEEDS), ratios)),
                     "inner_mean": float(np.mean(ratios)), "nodes_mean": float(np.mean(nodes))})
    chosen = TC.prefer_smallest([r["inner_mean"] for r in recs], [r["nodes_mean"] for r in recs])
    picks: Dict[str, np.ndarray] = {}
    refit_nodes, refit_ratio = [], {}
    for seed in SEEDS:
        m = train_rf_pick(X_fit, labels, GRID[chosen], seed)
        picks[f"fresh_s{seed}"] = np.asarray(m.predict(X_fr), np.int64)
        inner = np.asarray(m.predict(X_in), np.int64)
        refit_ratio[str(seed)] = inner_ratio(inner)
        refit_nodes.append(int(sum(e.tree_.node_count for e in m.estimators_)))
    np.savez(out / "picks.npz", **picks)
    result = {"chosen_setting_index": int(chosen), "chosen_setting": GRID[chosen], "grid": recs,
              "refit_inner_ratio_by_seed": refit_ratio, "refit_nodes_by_seed": refit_nodes,
              "cpu_s": float(time.process_time() - cpu0), "fit_rows": int(len(X_fit)),
              "inner_rows": int(len(X_in)), "fresh_rows": int(len(X_fr))}
    (out / "result.json").write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
    print(f"fit_trees: setting {chosen} written to {out}", flush=True)


def main(argv: Any = None) -> int:
    ap = argparse.ArgumentParser(description="idea 208 forest fit (tabular environment)")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    run(Path(args.input), Path(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
