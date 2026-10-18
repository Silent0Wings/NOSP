"""
Learnability baseline for the axis-split label: kNN in pose space (zero trained
parameters) and a pose-independent majority-class predictor, on the same
interleaved test split Model 1 is graded on. If kNN matches Model 1, the
accuracy ceiling is a property of the labels, not of the model.

Usage:  python knn_baseline.py --dataset <path.nospds> --out <report.md>
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "training"))
import dataset_preprocessor as dp  # noqa: E402

KS = (1, 5, 10, 25)


def knn_predict(train_feat, train_axis, test_feat, k, metric):
    if metric == "cosine":
        order = np.argsort(-(test_feat @ train_feat.T), axis=1)[:, :k]
    else:
        d2 = ((test_feat[:, None, :] - train_feat[None, :, :]) ** 2).sum(axis=2)
        order = np.argsort(d2, axis=1)[:, :k]
    return np.array([np.bincount(train_axis[row], minlength=3).argmax() for row in order])


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()

    _, records = dp.read_dataset(a.dataset)
    stats = dp.compute_norm_stats(records)
    split = dp.make_splits(records, strategy="interleaved", stats=stats)
    axis = np.asarray(records["bestAxis"], dtype=np.int64)
    dirs = dp.compute_unit_directions(records, stats)
    logr = np.log(dp.compute_radii(records, stats))
    scale = logr[split.train].std() or 1.0
    full = np.concatenate([dirs, (logr / scale)[:, None]], axis=1)

    tr, te = split.train, split.test
    rows = []
    for k in KS:
        acc_dir = float((knn_predict(dirs[tr], axis[tr], dirs[te], k, "cosine") == axis[te]).mean())
        acc_full = float((knn_predict(full[tr], axis[tr], full[te], k, "euclid") == axis[te]).mean())
        rows.append((k, acc_dir, acc_full))
    majority = int(np.bincount(axis[tr], minlength=3).argmax())
    const_acc = float((axis[te] == majority).mean())

    lines = ["# kNN / constant learnability baseline (axis label, interleaved test split)", "",
             f"dataset: `{a.dataset}` ({len(records)} records, test n={len(te)})", "",
             "| k | kNN direction only | kNN direction + log-distance |", "|---:|---:|---:|"]
    lines += [f"| {k} | {d:.4f} | {f:.4f} |" for k, d, f in rows]
    lines += ["", f"constant (majority axis {majority}): {const_acc:.4f}", ""]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
