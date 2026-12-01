"""
Idea 210: the forest arm's pick time (inference) for one mesh. Runs in the TABULAR environment (tools\\tabular\\.venv) on
the CPU, where the forest's answer is used. Idea 208 stored the forest's picks but not the forest itself, so this script
refits the stored setting with idea 208's own fitting function (fit_trees.train_rf_pick, with its tree_core features) and
the stored seed. It checks that the refit predictions equal the stored picks, then times predict on the test views.

    <tabular python> -B scripts\\time_forest.py --fit-input F --result R --picks P --seed 1337 --repeats 30 --out O

Exit 0 when the refit picks equal the stored picks, 1 otherwise. The JSON written to --out carries the numbers either way.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
IDEA208 = HERE.parents[1] / "208_picker_view_density" / "scripts"
if str(IDEA208) not in sys.path:
    sys.path.insert(0, str(IDEA208))

import fit_trees as FT  # noqa: E402  (idea 208, read only: the forest fit of idea 207)

TC = FT.TC  # idea 208's copy of idea 207's tree_core: the features


def labels_of(d: "np.lib.npyio.NpzFile") -> np.ndarray:
    """The same labels idea 208's fit_trees.run builds: the best kept plane of each fitting view."""
    keep = np.asarray(d["keep"], np.int64)
    fit_cost = np.asarray(d["fit_cost"], np.float64)
    fit_sah = np.asarray(d["fit_sah"], np.float64)
    return keep[np.argmin(fit_cost / fit_sah[:, None], axis=1)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="idea 210 forest pick time (tabular environment, CPU)")
    ap.add_argument("--fit-input", required=True)
    ap.add_argument("--result", required=True, help="idea 208's result.json for this level (chosen setting)")
    ap.add_argument("--picks", required=True, help="idea 208's stored picks.npz for this level")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--repeats", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    d = np.load(a.fit_input)
    setting = json.loads(Path(a.result).read_text(encoding="utf-8"))["chosen_setting"]
    X_fit = TC.tree_features(d["fit_dir"], d["fit_logr"])
    X_fr = TC.tree_features(d["fresh_dir"], d["fresh_logr"])
    labels = labels_of(d)

    t0 = time.perf_counter()
    model = FT.train_rf_pick(X_fit, labels, setting, int(a.seed))
    fit_s = time.perf_counter() - t0

    stored = np.asarray(np.load(a.picks)[f"fresh_s{a.seed}"], np.int64)
    pred = np.asarray(model.predict(X_fr), np.int64)  # also the warm-up call
    same = bool(np.array_equal(pred, stored))
    mismatches = int(np.sum(pred != stored))

    seconds = []
    for _ in range(int(a.repeats)):
        t = time.perf_counter()
        model.predict(X_fr)
        seconds.append(time.perf_counter() - t)
    med = float(np.median(seconds))
    out = {"same_picks": same, "mismatches": mismatches, "views": int(len(X_fr)), "repeats": int(a.repeats),
           "predict_s_median": med, "pick_ns_per_view": 1.0e9 * med / len(X_fr), "fit_s": float(fit_s),
           "nodes": int(sum(e.tree_.node_count for e in model.estimators_)), "setting": setting, "seed": int(a.seed),
           "where": "CPU, n_jobs=1, tabular environment"}
    Path(a.out).write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    print(f"time_forest: same_picks={same} mismatches={mismatches} pick_ns_per_view={out['pick_ns_per_view']:.1f}",
          flush=True)
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
