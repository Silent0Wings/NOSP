"""
Class balance of the split-mode label under alternative rules
(backlog `view-depth-mode-label-skew`, sub-task `class-balance-script`).

Both headrooms are percent-of-SAH from one labeler pass:
    headroomPct          = (sahCost - bestSplit.cost)       / sahCost * 100   (axis family)
    viewDepthHeadroomPct = (sahCost - viewDepthBestCost)    / sahCost * 100   (view-depth family)
Positive means the family beats unconstrained SAH. The current label
(`view_depth_mode_label`) is VIEW when vh > ah (view family wins), else bestAxis.

    python tools/training/mode_label_balance.py --dataset <file.nospds> [--dataset ...]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from nosp_schema import load_nosp_dataset  # noqa: E402
from nosp_train.model1 import VIEW_DEPTH_MODE, view_depth_mode_label  # noqa: E402

NAMES = ["X", "Y", "Z", "VIEW"]


def counts(labels):
    return [int((labels == c).sum()) for c in range(4)]


def report(path: Path) -> None:
    _, r = load_nosp_dataset(path)
    n = len(r)
    vh = np.asarray(r["viewDepthHeadroomPct"], dtype=np.float64)
    ah = np.asarray(r["headroomPct"], dtype=np.float64)
    axis = np.asarray(r["bestAxis"], dtype=np.int64)
    finite = np.isfinite(vh) & np.isfinite(ah)
    print(f"## {path.name}: {n} records")
    for name, h in (("headroomPct (axis)", ah), ("viewDepthHeadroomPct (view)", vh)):
        f = h[np.isfinite(h)]
        print(f"{name}: min {f.min():.3f}  median {np.median(f):.3f}  mean {f.mean():.3f}  max {f.max():.3f}  "
              f"(> 0 on {int((f > 0).sum())} = {100 * (f > 0).mean():.2f} %)")
    current = view_depth_mode_label(r)
    rules = [("current: vh > ah", current)]
    for margin in (0.5, 1.0):
        lab = axis.copy()
        lab[finite & (vh > ah + margin)] = VIEW_DEPTH_MODE
        rules.append((f"margin: vh > ah + {margin} pp", lab))
    lab = axis.copy()
    lab[finite & (vh > 0.0)] = VIEW_DEPTH_MODE
    rules.append(("absolute: vh > 0 (beats SAH)", lab))
    print("| rule | X | Y | Z | VIEW | VIEW % |")
    print("|---|---|---|---|---|---|")
    for name, lab in rules:
        c = counts(lab)
        print(f"| {name} | {c[0]} | {c[1]} | {c[2]} | {c[3]} | {100 * c[3] / n:.2f} % |")
    tail = current[int(0.8 * n):]
    print(f"contiguous last-20 % tail (the old eval split): {dict(zip(NAMES, counts(tail)))}")
    print()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", type=Path, required=True, action="append")
    for d in ap.parse_args(argv).dataset:
        report(d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
