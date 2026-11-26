"""
Idea 207: tree models fitted and evaluated in the TABULAR environment (tools/tabular/.venv: scikit-learn 1.6.1,
LightGBM 4.6.0, numpy 2.0.2). Started as a subprocess by scripts/run_flow.py with that interpreter, -B, a time limit,
stdout and stderr to a log. It imports numpy, scikit-learn, LightGBM and scripts/tree_core.py only: never the flow and
never any _shared module (those need torch, which this environment does not have).

  fit_trees.py --versions OUT.json
  fit_trees.py --input IN.npz --out DIR [--arms rf_pick,rf_cost,gbt_pick,gbt_rerank]

IN.npz keys: fit_dir (n,3), fit_logr (n), fit_sah (n), fit_cost (n,K) joined cost on the kept planes; inner_* the same
for the inner cap rows; fresh_dir (m,3), fresh_logr (m); keep (K) kept plane ids, ascending; plane_axis (153),
plane_offset (153) from idea 75's plane table; table_fit (n), table_inner (q), table_fresh (m): the plane each view's
refit kNN picks (for fit rows: leave-one-out, from the other fit rows).

Per arm and mesh: every setting of the grid is fitted for each seed on the FIT rows only and scored on the INNER rows
(pooled cost / pooled default SAH). The setting is chosen by prefer_smallest on the mean inner ratio over seeds. The
chosen setting is refitted for each seed (same random_state, so the same model); its fresh picks are written, and the
seed 1337 model is written as a flat binary (tree_core.write_flat). Fresh views never choose anything here.
Parity of the flat export is checked on the INNER rows by counted cost (relative 1e-9), as idea 201 does.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

warnings.filterwarnings("ignore", message="X does not have valid feature names")

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tree_core as TC  # noqa: E402  (pure numpy, this idea)

SEEDS = (1337, 2024, 7)
RF_PICK_GRID = [{"n_estimators": 64, "max_depth": d, "min_samples_leaf": leaf, "max_features": f}
                for d in (8, None) for leaf in (1, 2, 4) for f in ("sqrt", None)]                  # 12
RF_COST_GRID = [{"n_estimators": 32, "max_depth": d, "min_samples_leaf": leaf}
                for d in (8, None) for leaf in (1, 4)]                                              # 4
GBT_PICK_GRID = [{"num_leaves": nl, "n_estimators": 100, "learning_rate": lr, "min_child_samples": mc}
                 for nl in (7, 31) for lr in (0.05, 0.1) for mc in (2, 5)]                          # 8
GBT_RERANK_GRID = [{"num_leaves": nl, "n_estimators": ne, "learning_rate": lr}
                   for nl in (15, 31) for ne in (100, 200) for lr in (0.05, 0.1)]                    # 8
GRIDS = {"rf_pick": RF_PICK_GRID, "rf_cost": RF_COST_GRID, "gbt_pick": GBT_PICK_GRID,
         "gbt_rerank": GBT_RERANK_GRID}
EARLY_STOP_ROUNDS = 10


# -- fitting (every random state lives in a train_* function) -----------------------------------------------------

def train_rf_pick(X: np.ndarray, labels: np.ndarray, setting: Dict[str, Any], seed: int) -> Any:
    from sklearn.ensemble import RandomForestClassifier
    model = RandomForestClassifier(n_estimators=int(setting["n_estimators"]), max_depth=setting["max_depth"],
                                   min_samples_leaf=int(setting["min_samples_leaf"]),
                                   max_features=setting["max_features"], n_jobs=1, random_state=int(seed))
    return model.fit(X, labels)


def train_rf_cost(X: np.ndarray, Y: np.ndarray, setting: Dict[str, Any], seed: int) -> Any:
    from sklearn.ensemble import RandomForestRegressor
    model = RandomForestRegressor(n_estimators=int(setting["n_estimators"]), max_depth=setting["max_depth"],
                                  min_samples_leaf=int(setting["min_samples_leaf"]), n_jobs=1,
                                  random_state=int(seed))
    return model.fit(X, Y)


def train_gbt_pick(X: np.ndarray, y: np.ndarray, Xv: np.ndarray, yv: np.ndarray, setting: Dict[str, Any],
                   seed: int) -> Any:
    import lightgbm as lgb
    model = lgb.LGBMClassifier(objective="multiclass", n_estimators=int(setting["n_estimators"]),
                               learning_rate=float(setting["learning_rate"]),
                               num_leaves=int(setting["num_leaves"]),
                               min_child_samples=int(setting["min_child_samples"]), n_jobs=1, deterministic=True,
                               force_row_wise=True, verbose=-1, random_state=int(seed))
    model.fit(X, y, eval_set=[(Xv, yv)], callbacks=[lgb.early_stopping(EARLY_STOP_ROUNDS, verbose=False)])
    return model


def train_gbt_rerank(Xp: np.ndarray, yp: np.ndarray, setting: Dict[str, Any], seed: int) -> Any:
    import lightgbm as lgb
    model = lgb.LGBMRegressor(objective="regression", n_estimators=int(setting["n_estimators"]),
                              learning_rate=float(setting["learning_rate"]), num_leaves=int(setting["num_leaves"]),
                              n_jobs=1, deterministic=True, force_row_wise=True, verbose=-1,
                              random_state=int(seed))
    return model.fit(Xp, yp)


# -- exporting a fitted model to the flat layout -------------------------------------------------------------------

def _normalised(v: np.ndarray) -> np.ndarray:
    s = v.sum(axis=1, keepdims=True)
    return np.where(s > 0, v / np.where(s > 0, s, 1.0), 0.0)


def sk_trees(model: Any, kind: str) -> List[Dict[str, Any]]:
    out = []
    for est in model.estimators_:
        t = est.tree_
        leaf = t.children_left == -1
        if kind == "rf_pick":
            value = _normalised(np.asarray(t.value[:, 0, :], np.float64))
        else:
            value = np.asarray(t.value[:, :, 0], np.float64)
        out.append({"feature": np.where(leaf, -1, t.feature).astype(np.int64),
                    "threshold": np.asarray(t.threshold, np.float64),
                    "left": np.where(leaf, -1, t.children_left).astype(np.int64),
                    "right": np.where(leaf, -1, t.children_right).astype(np.int64),
                    "value": value, "tree_class": 0})
    return out


def _lgb_node(node: Dict[str, Any], feat: list, thr: list, left: list, right: list, val: list) -> int:
    idx = len(feat)
    if "leaf_value" in node:
        feat.append(-1)
        thr.append(0.0)
        left.append(-1)
        right.append(-1)
        val.append([float(node["leaf_value"])])
        return idx
    if node.get("decision_type") != "<=":
        raise ValueError(f"unexpected LightGBM decision type {node.get('decision_type')!r}")
    feat.append(int(node["split_feature"]))
    thr.append(float(node["threshold"]))
    left.append(-1)
    right.append(-1)
    val.append([0.0])
    left[idx] = _lgb_node(node["left_child"], feat, thr, left, right, val)
    right[idx] = _lgb_node(node["right_child"], feat, thr, left, right, val)
    return idx


def lgb_trees(booster: Any, num_it: int, classes: int) -> List[Dict[str, Any]]:
    """Full tree dump (only for the chosen setting: dump_model is slow on every grid fit)."""
    dump = booster.dump_model(num_iteration=int(num_it))
    out = []
    for ti, info in enumerate(dump["tree_info"]):
        feat, thr, left, right, val = [], [], [], [], []
        _lgb_node(info["tree_structure"], feat, thr, left, right, val)
        out.append({"feature": np.asarray(feat, np.int64), "threshold": np.asarray(thr, np.float64),
                    "left": np.asarray(left, np.int64), "right": np.asarray(right, np.int64),
                    "value": np.asarray(val, np.float64), "tree_class": ti % classes})
    return out


def lgb_nodes(booster: Any, n_trees: int) -> int:
    """Total nodes of the first n_trees trees, from the model text: a tree with L leaves has 2L-1 nodes."""
    leaves = [int(line.split("=", 1)[1]) for line in booster.model_to_string().splitlines()
              if line.startswith("num_leaves=")]
    return int(sum(2 * nl - 1 for nl in leaves[:int(n_trees)]))


# -- one fit of one arm -------------------------------------------------------------------------------------------

def prepare(d: Any) -> Dict[str, Any]:
    keep = np.asarray(d["keep"], np.int64)
    D: Dict[str, Any] = {"keep": keep, "axis": np.asarray(d["plane_axis"], np.int64),
                         "offset": np.asarray(d["plane_offset"], np.float64)}
    for part in ("fit", "inner"):
        D[f"{part}_dir"] = np.asarray(d[f"{part}_dir"], np.float64)
        D[f"{part}_logr"] = np.asarray(d[f"{part}_logr"], np.float64)
        D[f"{part}_sah"] = np.asarray(d[f"{part}_sah"], np.float64)
        D[f"{part}_cost"] = np.asarray(d[f"{part}_cost"], np.float64)
        D[f"{part}_ratio"] = D[f"{part}_cost"] / D[f"{part}_sah"][:, None]
    D["fresh_dir"] = np.asarray(d["fresh_dir"], np.float64)
    D["fresh_logr"] = np.asarray(d["fresh_logr"], np.float64)
    D["table_fit"] = np.asarray(d["table_fit"], np.int64)
    D["table_inner"] = np.asarray(d["table_inner"], np.int64)
    D["table_fresh"] = np.asarray(d["table_fresh"], np.int64)
    D["fixed"] = int(keep[np.argmin(D["fit_ratio"].mean(axis=0))])
    lab_col = np.argmin(D["fit_ratio"], axis=1)
    D["lab_plane"] = keep[lab_col]
    # gbt_pick classes: the planes that are cheapest for at least two fit rows. A row whose cheapest plane is rarer
    # is relabelled to its cheapest class (fit rows only; the same rule for inner and fresh rows at prediction time).
    counts = np.bincount(lab_col, minlength=len(keep))
    cc = np.flatnonzero(counts >= 2)
    if len(cc) < 2:
        raise ValueError("fewer than two planes are cheapest for at least two fit rows")
    D["cc"] = cc
    D["gbt_y_fit"] = np.argmin(D["fit_ratio"][:, cc], axis=1).astype(np.int64)
    D["gbt_y_inner"] = np.argmin(D["inner_ratio"][:, cc], axis=1).astype(np.int64)
    D["X_fit"] = TC.tree_features(D["fit_dir"], D["fit_logr"])
    D["X_inner"] = TC.tree_features(D["inner_dir"], D["inner_logr"])
    D["X_fresh"] = TC.tree_features(D["fresh_dir"], D["fresh_logr"])
    n_fit = len(D["fit_dir"])
    cand, ang, gap, _ = TC.propose_candidates(D["fit_dir"], D["fit_logr"], D["fit_dir"], D["fit_logr"], D["lab_plane"],
                                              D["fixed"], self_index=np.arange(n_fit), table_pick=D["table_fit"])
    D["rr_fit"] = _pairs(D, D["X_fit"], cand, ang, gap, D["table_fit"])
    D["rr_fit"] = (D["rr_fit"][0], D["fit_ratio"][D["rr_fit"][1], np.searchsorted(keep, D["rr_fit"][3])])
    for part in ("inner", "fresh"):
        cand, ang, gap, _ = TC.propose_candidates(D[f"{part}_dir"], D[f"{part}_logr"], D["fit_dir"], D["fit_logr"],
                                                  D["lab_plane"], D["fixed"], table_pick=D[f"table_{part}"])
        D[f"rr_{part}"] = _pairs(D, D[f"X_{part}"], cand, ang, gap, D[f"table_{part}"])
    return D


def _pairs(D: Dict[str, Any], Xview: np.ndarray, cand: np.ndarray, ang: np.ndarray, gap: np.ndarray,
           tpick: np.ndarray) -> Any:
    return TC.pair_matrix(Xview, cand, ang, gap, D["axis"], D["offset"], table_pick=tpick)


def _cols(D: Dict[str, Any], planes: np.ndarray) -> np.ndarray:
    return np.searchsorted(D["keep"], np.asarray(planes, np.int64))


def _counted(D: Dict[str, Any], picks: np.ndarray) -> np.ndarray:
    """Counted inner cost of each pick (the cost of the chosen kept plane on that inner row)."""
    return D["inner_cost"][np.arange(len(picks)), _cols(D, picks)]


def _parity(D: Dict[str, Any], flat_picks: np.ndarray, lib_picks: np.ndarray) -> Dict[str, float]:
    """Counted-cost agreement (idea 201's rule, relative 1e-9) and, beside it, index agreement."""
    c1, c2 = _counted(D, flat_picks), _counted(D, lib_picks)
    return {"parity_share": float(np.mean(np.isclose(c1, c2, rtol=1e-9, atol=0.0))),
            "parity_index_share": float(np.mean(np.asarray(flat_picks) == np.asarray(lib_picks)))}


def fit_arm(arm: str, setting: Dict[str, Any], seed: int, D: Dict[str, Any], need_fresh: bool,
            want_flat: bool) -> Dict[str, Any]:
    t0 = time.process_time()
    flat = None
    parity: Optional[Dict[str, float]] = None
    if arm == "rf_pick":
        m = train_rf_pick(D["X_fit"], D["lab_plane"], setting, seed)
        inner = np.asarray(m.predict(D["X_inner"]), np.int64)
        fresh = np.asarray(m.predict(D["X_fresh"]), np.int64) if need_fresh else None
        nodes = int(sum(e.tree_.node_count for e in m.estimators_))
        if want_flat:
            flat = TC.build_flat(TC.KIND_RF_PICK, sk_trees(m, "rf_pick"), m.classes_, 8, len(m.classes_))
            parity = _parity(D, TC.flat_pick(flat, D["X_inner"]), inner)
    elif arm == "rf_cost":
        m = train_rf_cost(D["X_fit"], D["fit_ratio"], setting, seed)
        inner = D["keep"][np.argmin(m.predict(D["X_inner"]), axis=1)]
        fresh = D["keep"][np.argmin(m.predict(D["X_fresh"]), axis=1)] if need_fresh else None
        nodes = int(sum(e.tree_.node_count for e in m.estimators_))
        if want_flat:
            flat = TC.build_flat(TC.KIND_RF_COST, sk_trees(m, "rf_cost"), D["keep"], 8, len(D["keep"]))
            parity = _parity(D, TC.flat_pick(flat, D["X_inner"]), inner)
    elif arm == "gbt_pick":
        m = train_gbt_pick(D["X_fit"], D["gbt_y_fit"], D["X_inner"], D["gbt_y_inner"], setting, seed)
        classes = len(D["cc"])
        num_it = m.best_iteration_ or (m.booster_.num_trees() // classes)
        out_plane = D["keep"][D["cc"]]
        inner = out_plane[np.asarray(m.predict(D["X_inner"]), np.int64)]
        fresh = out_plane[np.asarray(m.predict(D["X_fresh"]), np.int64)] if need_fresh else None
        nodes = lgb_nodes(m.booster_, num_it * classes)
        if want_flat:
            trees = lgb_trees(m.booster_, num_it, classes)
            flat = TC.build_flat(TC.KIND_GBT_PICK, trees, out_plane, 8, 1)
            parity = _parity(D, TC.flat_pick(flat, D["X_inner"]), inner)
    elif arm == "gbt_rerank":
        X, y = D["rr_fit"]
        m = train_gbt_rerank(X, y, setting, seed)
        Xi, vi, si, pi = D["rr_inner"]
        pred_i = m.predict(Xi)
        inner = TC.pick_per_view(pred_i, vi, pi, len(D["inner_dir"]))
        fresh = None
        if need_fresh:
            Xf, vf, sf, pf = D["rr_fresh"]
            fresh = TC.pick_per_view(m.predict(Xf), vf, pf, len(D["fresh_dir"]))
        num_it = m.best_iteration_ or m.booster_.num_trees()
        nodes = lgb_nodes(m.booster_, num_it)
        if want_flat:
            trees = lgb_trees(m.booster_, num_it, 1)
            flat = TC.build_flat(TC.KIND_GBT_RERANK, trees, [], 15 + 1, 1)
            scores = TC.flat_scores(flat, Xi)
            parity = _parity(D, TC.pick_per_view(scores, vi, pi, len(D["inner_dir"])), inner)
            parity["parity_max_abs_score_diff"] = float(np.max(np.abs(scores - pred_i)))
    else:
        raise ValueError(f"unknown arm {arm}")
    return {"inner": np.asarray(inner, np.int64), "fresh": None if fresh is None else np.asarray(fresh, np.int64),
            "nodes": int(nodes), "flat": flat, "parity": parity, "cpu_s": float(time.process_time() - t0)}


def pooled_inner(D: Dict[str, Any], picks: np.ndarray) -> float:
    return float(_counted(D, picks).sum() / D["inner_sah"].sum())


def run_mesh(d: Any, arms: List[str]) -> Dict[str, Any]:
    D = prepare(d)
    result: Dict[str, Any] = {"fixed_plane": D["fixed"], "kept_planes": int(len(D["keep"])),
                              "fit_rows": int(len(D["fit_dir"])), "inner_rows": int(len(D["inner_dir"])),
                              "fresh_rows": int(len(D["fresh_dir"])), "arms": {}, "grid": {}}
    picks: Dict[str, np.ndarray] = {}
    for arm in arms:
        grid = GRIDS[arm]
        recs = []
        grid_cpu = 0.0
        for setting in grid:
            ratios, nodes, cpu = [], [], 0.0
            for seed in SEEDS:
                r = fit_arm(arm, setting, seed, D, need_fresh=False, want_flat=False)
                ratios.append(pooled_inner(D, r["inner"]))
                nodes.append(r["nodes"])
                cpu += r["cpu_s"]
            grid_cpu += cpu
            recs.append({"setting": setting, "inner_ratio_by_seed": dict(zip(map(str, SEEDS), ratios)),
                         "inner_mean": float(np.mean(ratios)), "nodes_mean": float(np.mean(nodes)),
                         "cpu_s": cpu})
        chosen = TC.prefer_smallest([r["inner_mean"] for r in recs], [r["nodes_mean"] for r in recs])
        chosen_cpu = 0.0
        flat_model, parity = None, None
        for seed in SEEDS:
            r = fit_arm(arm, grid[chosen], seed, D, need_fresh=True, want_flat=(seed == SEEDS[0]))
            chosen_cpu += r["cpu_s"]
            picks[f"{arm}_inner_s{seed}"] = r["inner"]
            picks[f"{arm}_fresh_s{seed}"] = r["fresh"]
            if r["flat"] is not None:
                flat_model, parity = r["flat"], r["parity"]
        result["arms"][arm] = {"chosen_setting_index": int(chosen), "chosen_setting": grid[chosen],
                               "grid_size": len(grid),
                               "per_seed": {str(s): {"inner_ratio": pooled_inner(D, picks[f"{arm}_inner_s{s}"])}
                                            for s in SEEDS},
                               "inner_mean": recs[chosen]["inner_mean"], "nodes_mean_chosen": recs[chosen]["nodes_mean"],
                               "cpu_s_grid": grid_cpu, "cpu_s_chosen_refit": chosen_cpu,
                               "flat_model_seed": SEEDS[0], "flat_model_file": f"{arm}_s{SEEDS[0]}.bin",
                               "flat_nodes": int(len(flat_model["feature"])), "flat_parity": parity,
                               "_flat": flat_model}
        result["grid"][arm] = recs
    return {"result": result, "picks": picks}


def run(input_path: Path, out: Path, arms: List[str]) -> None:
    d = np.load(input_path)
    out.mkdir(parents=True, exist_ok=True)
    got = run_mesh(d, arms)
    result = got["result"]
    for arm in arms:
        flat = result["arms"][arm].pop("_flat")
        result["arms"][arm]["flat_bytes"] = TC.write_flat(out / result["arms"][arm]["flat_model_file"], flat)
        result["arms"][arm]["flat_kind"] = TC.KIND_NAMES[flat["kind"]]
    np.savez(out / "picks.npz", **got["picks"])
    (out / "result.json").write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
    print(f"fit_trees: {len(arms)} arms written to {out}", flush=True)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 207 tree fits (tabular environment)")
    ap.add_argument("--versions", help="write the library versions to this json and exit")
    ap.add_argument("--input")
    ap.add_argument("--out")
    ap.add_argument("--arms", default=",".join(TC.ARMS))
    args = ap.parse_args(argv)
    if args.versions:
        import sklearn
        import lightgbm
        info = {"python": sys.version.split()[0], "numpy": np.__version__, "scikit-learn": sklearn.__version__,
                "lightgbm": lightgbm.__version__}
        Path(args.versions).write_text(json.dumps(info, indent=1), encoding="utf-8")
        print(f"fit_trees versions: {info}", flush=True)
        return 0
    if not args.input or not args.out:
        ap.error("--input and --out are required")
    arms = [a for a in args.arms.split(",") if a]
    for a in arms:
        if a not in TC.ARMS:
            ap.error(f"unknown arm {a}")
    run(Path(args.input), Path(args.out), arms)
    return 0


if __name__ == "__main__":
    sys.exit(main())
