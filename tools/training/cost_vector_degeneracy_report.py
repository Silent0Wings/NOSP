"""
Per-axis degenerate (non-finite) candidate ranges of a .nospds cost vector
(backlog `cost-vector-degenerate-candidates-policy`, sub-task `degeneracy-report`).

Prints, per axis, which grid steps k (t = k / 50) are non-finite on how many
rows, the contiguous degenerate t ranges shared by every row, and whether those
ranges intersect the offset head's output band (default (0.1, 0.9)).

    python tools/training/cost_vector_degeneracy_report.py --dataset <file.nospds> [--band 0.1 0.9]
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
from nosp_train.losses import AXIS_COUNT, STEPS_PER_AXIS  # noqa: E402

AXES = "XYZ"


def ranges(steps):
    """Contiguous runs of sorted step indices -> list of (first, last)."""
    out = []
    for k in steps:
        if out and k == out[-1][1] + 1:
            out[-1][1] = k
        else:
            out.append([k, k])
    return [tuple(r) for r in out]


def report(path: Path, band_lo: float, band_hi: float) -> int:
    _, recs = load_nosp_dataset(path)
    costs = np.asarray(recs["costVector"], dtype=np.float64).reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    n = costs.shape[0]
    bad = ~np.isfinite(costs)  # (rows, axis, step)
    print(f"# {path.name}: {n} rows, {AXIS_COUNT} x {STEPS_PER_AXIS + 1} candidates")
    print(f"non-finite per row: min {bad.sum(axis=(1, 2)).min()}, max {bad.sum(axis=(1, 2)).max()}")
    intersects = False
    for a in range(AXIS_COUNT):
        per_step = bad[:, a, :].sum(axis=0)
        always = [k for k in range(STEPS_PER_AXIS + 1) if per_step[k] == n]
        sometimes = [k for k in range(STEPS_PER_AXIS + 1) if 0 < per_step[k] < n]
        rs = ranges(always)
        t_ranges = [(k0 / STEPS_PER_AXIS, k1 / STEPS_PER_AXIS) for k0, k1 in rs]
        hit = [r for r in t_ranges if r[1] > band_lo and r[0] < band_hi]
        intersects |= bool(hit)
        print(f"axis {AXES[a]}: degenerate on EVERY row at k {rs} -> t {[(round(x, 2), round(y, 2)) for x, y in t_ranges]}"
              f"; on SOME rows at k {ranges(sometimes)}"
              f"; intersects head band ({band_lo}, {band_hi}): {'YES ' + str([(round(x, 2), round(y, 2)) for x, y in hit]) if hit else 'no'}")
    return 1 if intersects else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", type=Path, required=True, action="append")
    ap.add_argument("--band", type=float, nargs=2, default=(0.1, 0.9))
    a = ap.parse_args(argv)
    worst = 0
    for d in a.dataset:
        worst = max(worst, report(d, a.band[0], a.band[1]))
        print()
    # exit 1 = a degenerate span lies inside the head's band (informational, not an error)
    return worst


if __name__ == "__main__":
    sys.exit(main())
