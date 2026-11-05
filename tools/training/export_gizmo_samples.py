#!/usr/bin/env python3
"""
Export dataset labels and a model's predictions for nosp_partition_gizmo_demo --samples.

    python tools/training/export_gizmo_samples.py --labels D.nospds --mesh M.obj \
        --out samples.csv [--predictions PRED.csv] [--max-radius R]

Reads the dataset's camera positions and best (axis, t), and optionally the root-mode
predictions CSV v1 made from the SAME dataset (its eval_dataset_sha256 must match). Writes
view_id,x,y,z,best_axis,best_offset,pred_axis,pred_offset, mesh-relative and in units of
the mesh's largest AABB extent, the framing LoadDemoBunnyNormalized uses: an offset is the
plane's position on its axis, so offset = (t - 0.5) * extent[axis] / largest extent.

--max-radius keeps views within that distance of the mesh centre, in the same units.
pred_axis and pred_offset are empty for a view without a prediction.

Exit 0 on success, 2 on a bad input or a dataset mismatch.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path
from typing import Dict, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_preprocessor import read_dataset  # noqa: E402


class InputError(ValueError):
    pass


def mesh_bounds(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """AABB of all `v` records, as nosp::render::LoadDemoBunnyNormalized frames the mesh."""
    points = []
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                points.append([float(x) for x in line.split()[1:4]])
    if not points:
        raise InputError(f"{path}: no vertices")
    arr = np.asarray(points, dtype=np.float64)
    return arr.min(axis=0), arr.max(axis=0)


def read_predictions(path: Path, labels_sha: str) -> Dict[int, Tuple[int, float]]:
    """Root-mode rows view_id,axis,t; refuses predictions made from another dataset."""
    rows: Dict[int, Tuple[int, float]] = {}
    sha = None
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("#"):
                found = re.search(r"eval_dataset_sha256=([0-9a-f]{64})", line)
                sha = found.group(1) if found else sha
                continue
            parts = line.split(",")
            if len(parts) != 3 or not parts[0].isdigit():
                continue  # the column header, or a blank line
            rows[int(parts[0])] = (int(parts[1]), float(parts[2]))
    if sha is None:
        raise InputError(f"{path}: no eval_dataset_sha256")
    if sha != labels_sha:
        raise InputError(f"{path}: made from dataset {sha}, not the labels {labels_sha}")
    if not rows:
        raise InputError(f"{path}: no prediction rows")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Export gizmo samples")
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, default=None)
    parser.add_argument("--max-radius", type=float, default=None)
    args = parser.parse_args()
    try:
        lo, hi = mesh_bounds(args.mesh)
        extent = hi - lo
        largest = float(extent.max())
        if largest <= 0.0:
            raise InputError(f"{args.mesh}: flat mesh")
        center = (lo + hi) * 0.5
        _, records = read_dataset(args.labels)
        preds = {}
        if args.predictions is not None:
            sha = hashlib.sha256(args.labels.read_bytes()).hexdigest()
            preds = read_predictions(args.predictions, sha)
    except (OSError, ValueError) as exc:
        print(f"export_gizmo_samples: {exc}", file=sys.stderr)
        return 2

    pose = records["pose"]
    pos = (np.stack([pose["posX"], pose["posY"], pose["posZ"]], axis=1).astype(np.float64) - center) / largest
    written = 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="\n", encoding="utf-8") as fh:
        fh.write(f"# nosp gizmo samples v1 labels={args.labels.name} mesh={args.mesh.name}\n")
        fh.write("view_id,x,y,z,best_axis,best_offset,pred_axis,pred_offset\n")
        for i in range(len(records)):
            if args.max_radius is not None and np.linalg.norm(pos[i]) > args.max_radius:
                continue
            axis = int(records["bestAxis"][i])
            offset = (float(records["bestT"][i]) - 0.5) * extent[axis] / largest
            pred_text = ","
            if i in preds:
                pa, pt = preds[i]
                pred_text = f"{pa},{(pt - 0.5) * extent[pa] / largest:.6f}"
            fh.write(f"{i},{pos[i][0]:.6f},{pos[i][1]:.6f},{pos[i][2]:.6f},{axis},{offset:.6f},{pred_text}\n")
            written += 1
    print(f"export_gizmo_samples: wrote {written} samples to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
